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
const { config: profile, sources } = JSON.parse(fs.readFileSync(0, 'utf8'))
const reviewRules = new Set(['react/no-array-index-key', 'react-hooks/immutability',
  'vue/no-setup-props-reactivity-loss', 'vue/no-ref-object-reactivity-loss'])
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
  const rules = { ...profile.base, ...profile.complexity }
  const plugins = {}
  if (vue) languageOptions.parser = load('vue-eslint-parser')
  const framework = vue ? profile.vue : react ? profile.react : {}
  for (const name of new Set(Object.keys(framework).map(id => id.split('/')[0]))) {
    try {
      plugins[name] = load('eslint-plugin-' + name)
    } catch (error) {
      gap(file, error.message)
      if (name === 'react') delete rules['no-unused-vars'] // JSX bindings need jsx-uses-vars.
    }
  }
  for (const [id, options] of Object.entries(framework)) {
    const [name, key] = id.split('/')
    if (!plugins[name]) continue
    if (plugins[name].rules[key]) rules[id] = options
    else gap(file, 'unsupported rule ' + id)
  }
  return { files: ['**/*.{js,jsx,mjs,cjs,vue}'], languageOptions, rules, plugins }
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
    const complexity = Object.hasOwn(profile.complexity, rule)
    const level = complexity || hostGlobal || reviewRules.has(rule) ? 'Review' : m.severity === 2 ? 'Error' : 'Warning'
    report.findings.push({ file, line: m.line, column: m.column, rule, level,
      ...(complexity && { role: 'complexity' }),
      message: m.message.split('\n')[0].slice(0, 240) })
  }
}

for (const input of sources) {
  try { lint(input) } catch (error) { gap(input.file, error.message) }
}
process.stdout.write(JSON.stringify(report))
