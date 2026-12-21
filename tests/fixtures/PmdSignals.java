import java.util.*;
import java.io.*;
import java.math.BigDecimal;
import java.text.SimpleDateFormat;
import javax.crypto.spec.*;
import org.slf4j.Logger;
class Signals {
 static SimpleDateFormat sdf = new SimpleDateFormat("yyyy");
 static Signals instance;
 static Signals getInstance() {
   if (instance == null) instance = new Signals();
   return instance;
 }
 public boolean equals(Object other) {return false;}
 void run(String s, double x, int i, Logger log) throws Exception {
    sdf.format(new Date());
    BigDecimal n = new BigDecimal(0.1);
    if (s == null && s.isEmpty()) return;
    if (s.isEmpty() && s != null) return;
    if (s.equals(null)) return;
    if (x == Double.NaN) return;
    try { System.out.println(s); } finally { throw new Exception(); }
 }
 void f(String s, int i, Logger log) throws Exception {
    FileInputStream in = new FileInputStream(s);
    s.trim();
    i = i;
    switch (i) {
      case 1: i++;
      case 2: i--; break;
      default: i = 0;
    }
    boolean b;
    if (b = s.isEmpty()) return;
    try { log.info("hello {}", s, i); } catch (Throwable e) { throw new RuntimeException(e.getMessage()); }
    if (true) return;
    List<Integer> list = new ArrayList<>();
    list.contains("x");
    try { System.out.println(i); } finally { return; }
 }
 void keys() {
    new SecretKeySpec("0123456789abcdef".getBytes(), "AES");
    byte[] iv = "secret iv in here".getBytes();
    new IvParameterSpec(iv);
 }
}
