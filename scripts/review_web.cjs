// Read selected source text only. Do not evaluate project config, parsers or processors.
'use strict'
const fs = require('node:fs')
const path = require('node:path')
const modules = process.argv[2]
const report = { versions: {}, findings: [], gaps: [] }

function load(name) {
  const dir = path.join(modules, name)
  report.versions[name] = require(path.join(dir, 'package.json')).version
  return require(dir)
}

const { Linter } = load('eslint')
const globals = load('globals')
const linter = new Linter({ configType: 'flat' })
const errorRules = new Set(['no-undef', 'no-unreachable', 'react-hooks/rules-of-hooks',
  'react/no-direct-mutation-state', 'vue/no-mutating-props', 'vue/return-in-computed-property',
  'vue/no-async-in-computed-properties'])
const reviewRules = new Set(['react/no-array-index-key', 'react-hooks/immutability',
  'vue/no-setup-props-reactivity-loss', 'vue/no-ref-object-reactivity-loss'])
const baseRules = {
  'no-undef': 'error',
  'no-unused-vars': ['warn', { args: 'after-used', argsIgnorePattern: '^_', caughtErrors: 'none' }],
  'no-cond-assign': ['warn', 'except-parens'],
  'no-empty': 'warn',
  'no-fallthrough': 'warn',
  eqeqeq: ['warn', 'always', { null: 'ignore' }],
  'no-unreachable': 'error',
  'no-dupe-else-if': 'warn',
  'no-self-assign': 'warn',
  'no-constant-binary-expression': 'warn'
}
const reactRules = {
  react: ['jsx-key', 'no-array-index-key', 'no-direct-mutation-state', 'jsx-uses-vars', 'jsx-uses-react'],
  'react-hooks': ['rules-of-hooks', 'exhaustive-deps', 'immutability']
}
const vueRules = {
  vue: ['no-mutating-props', 'no-side-effects-in-computed-properties', 'no-async-in-computed-properties',
    'return-in-computed-property', 'require-v-for-key', 'valid-v-for',
    'no-setup-props-reactivity-loss', 'no-ref-object-reactivity-loss']
}

function gap(file, reason) {
  report.gaps.push({ file, reason: 'ESLint: ' + reason.split('\n')[0].slice(0, 240) })
}

function config(file, code) {
  const vue = /\.vue$/i.test(file)
  const react = !vue && (/\.jsx$/i.test(file) || /['"]react(?:\/[^'"]+)?['"]|<[A-Za-z][\w.:-]*[\s/>]|<>/.test(code))
  const commonjs = /\.cjs$/i.test(file)
  const languageOptions = {
    sourceType: commonjs ? 'commonjs' : 'module',
    globals: commonjs ? globals.node : globals.browser,
    parserOptions: { ecmaFeatures: { jsx: react } }
  }
  const rules = { ...baseRules }
  const plugins = {}
  if (vue) languageOptions.parser = load('vue-eslint-parser')
  for (const [name, names] of Object.entries(vue ? vueRules : react ? reactRules : {})) {
    try {
      const plugin = plugins[name] = load('eslint-plugin-' + name)
      for (const key of names) {
        if (plugin.rules[key]) rules[name + '/' + key] = 'warn'
        else gap(file, 'unsupported rule ' + name + '/' + key)
      }
    } catch (error) {
      gap(file, error.message)
      if (name === 'react') delete rules['no-unused-vars'] // JSX bindings need jsx-uses-vars.
    }
  }
  if (rules['vue/no-mutating-props']) rules['vue/no-mutating-props'] = ['warn', { shallowOnly: true }]
  return { files: ['**/*.{js,jsx,mjs,cjs,vue}'], languageOptions, rules, plugins }
}

function reportIndexKeys(file, source, parser) {
  if (!source.ast.templateBody) return
  parser.AST.traverseNodes(source.ast.templateBody, {
    enterNode(node) {
      if (node.type !== 'VElement') return
      const attrs = node.startTag.attributes.filter(a => a.directive)
      const key = attrs.find(a => a.key.name.name === 'bind' && a.key.argument?.name === 'key')
      const loop = attrs.find(a => a.key.name.name === 'for')
      const expr = key?.value?.expression
      const vars = loop?.value?.expression?.left
      if (expr?.type !== 'Identifier' || !vars || vars.findIndex(v => v.name === expr.name) < 1) return
      report.findings.push({ file, line: key.loc.start.line, column: key.loc.start.column + 1,
        rule: 'v-for-index-key', level: 'Review', message: 'Verify identity after filtering or reordering.' })
    },
    leaveNode() {}
  })
}

function lint({ file, code }) {
  const options = config(file, code)
  // A fixed virtual name also handles absolute paths and unusual filenames on Windows.
  const filename = 'source' + path.extname(file).toLowerCase()
  const messages = linter.verify(code, [options], { filename, allowInlineConfig: false })
  const source = linter.getSourceCode()
  const asyncGetters = new Set()
  for (const m of messages) {
    const rule = m.ruleId
    if (!rule || m.fatal) {
      gap(file, m.message)
      continue
    }
    if (rule === 'vue/valid-v-for' && m.messageId !== 'requireKey') continue
    // The compiler also reports mutable locals unrelated to props or state.
    if (rule === 'react-hooks/immutability') {
      const diagnostic = m.message.split('\n\n').slice(0, 2).join(' ')
      if (!/\b(props|useState|useReducer)\b|state variable/i.test(diagnostic)) continue
    }
    if (rule === 'vue/no-async-in-computed-properties') {
      // One getter can be flagged for both the async modifier and each await.
      let node = source.getNodeByRangeIndex(source.getIndexFromLoc({ line: m.line, column: m.column - 1 }))
      while (node && !['FunctionExpression', 'ArrowFunctionExpression', 'Property'].includes(node.type)) {
        node = node.parent
      }
      if (node && asyncGetters.has(node)) continue
      if (node) asyncGetters.add(node)
    }
    const ident = rule === 'no-undef' && m.message.match(/^'([^']+)'/)?.[1]
    const hostGlobal = ident && (Object.hasOwn(globals.node, ident) || Object.hasOwn(globals.browser, ident))
    const level = hostGlobal || reviewRules.has(rule) ? 'Review' : errorRules.has(rule) ? 'Error' : 'Warning'
    report.findings.push({ file, line: m.line, column: m.column, rule, level,
      message: m.message.split('\n')[0].slice(0, 240) })
  }
  if (source && options.languageOptions.parser) reportIndexKeys(file, source, options.languageOptions.parser)
}

for (const input of JSON.parse(fs.readFileSync(0, 'utf8'))) {
  try { lint(input) } catch (error) { gap(input.file, error.message) }
}
process.stdout.write(JSON.stringify(report))
