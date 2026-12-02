// TODO(review): needs a human review: dense code, no automatic test,
// DirectWrite objects are not released, the GDI check compares only the family name.
// Usage: render.exe OUTPUT_DIR
// Renders LatoVar and Arial (the control) text with GDI and DirectWrite, and writes PNG files.
using System; using System.Collections.Generic; using System.Drawing; using System.Drawing.Imaging;
using System.IO; using System.Runtime.InteropServices; using System.Text;
[StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct LOGFONT { public int H, W, Esc, Ori, Weight; public byte Italic, Under, Strike, Charset, OutPrec, Clip, Quality, Pitch; [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string Face; }
[StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct ENUMLF { public LOGFONT lf; [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 64)] public string Full; [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string Style; }
[StructLayout(LayoutKind.Sequential)] struct RUN { public IntPtr Face; public float Em; public uint N; public IntPtr Idx, Adv, Off; public int Side; public uint Bidi; }
static class P {
  const string G = "gdi32";
  [DllImport(G, CharSet = CharSet.Unicode)] static extern IntPtr CreateFontIndirect(ref LOGFONT f);
  [DllImport(G)] static extern IntPtr SelectObject(IntPtr dc, IntPtr o);
  [DllImport(G)] static extern bool GdiFlush();
  [DllImport(G)] static extern bool DeleteObject(IntPtr o);
  [DllImport(G)] static extern IntPtr CreateCompatibleDC(IntPtr dc);
  [DllImport(G)] static extern int SetBkMode(IntPtr dc, int m);
  [DllImport(G)] static extern uint SetTextAlign(IntPtr dc, uint a);
  [DllImport(G)] static extern bool BitBlt(IntPtr d, int x, int y, int w, int h, IntPtr s, int sx, int sy, uint op);
  [DllImport(G)] static extern bool PatBlt(IntPtr d, int x, int y, int w, int h, uint op);
  [DllImport(G, CharSet = CharSet.Unicode)] static extern bool TextOut(IntPtr dc, int x, int y, string s, int n);
  [DllImport(G, CharSet = CharSet.Unicode)] static extern int GetTextFace(IntPtr dc, int n, StringBuilder s);
  delegate int EnumProc(ref ENUMLF e, IntPtr m, uint t, IntPtr l);
  [DllImport(G, CharSet = CharSet.Unicode)] static extern int EnumFontFamiliesEx(IntPtr dc, ref LOGFONT f, EnumProc p, IntPtr l, uint fl);
  [DllImport("dwrite")] static extern int DWriteCreateFactory(int t, ref Guid g, out IntPtr f);
  static T V<T>(IntPtr o, int i) { return (T)(object)Marshal.GetDelegateForFunctionPointer(Marshal.ReadIntPtr(Marshal.ReadIntPtr(o), i * IntPtr.Size), typeof(T)); }
  static void Ok(int hr) { Marshal.ThrowExceptionForHR(hr); }
  delegate int D1(IntPtr t, out IntPtr o);
  delegate int D1b(IntPtr t, out IntPtr o, int b);
  [UnmanagedFunctionPointer(CallingConvention.StdCall, CharSet = CharSet.Unicode)] delegate int DFind(IntPtr t, [MarshalAs(UnmanagedType.LPWStr)] string n, out uint i, out int e);
  delegate int DIdx(IntPtr t, uint i, out IntPtr o);
  delegate int DMatch(IntPtr t, int w, int st, int sl, out IntPtr o);
  delegate int DGet(IntPtr t);
  delegate int DGl(IntPtr t, uint[] c, uint n, ushort[] g);
  delegate int DRt(IntPtr t, IntPtr dc, uint w, uint h, out IntPtr o);
  delegate IntPtr DDc(IntPtr t);
  delegate int DPpd(IntPtr t, float f);
  delegate int DParams(IntPtr t, float g, float c, float ct, int geo, int mode, out IntPtr o);
  delegate int DDraw(IntPtr t, float x, float y, int m, ref RUN r, IntPtr p, uint col, IntPtr box);
  static readonly int[] Sizes = { 9, 10, 11, 12, 13, 14 };
  static readonly string[] WN = { "Hairline", "Thin", "Light", "", "Medium", "Semibold", "Bold", "Heavy", "Black" };
  const string T = "Hamburgefonstiv 0123456789 AVATAR Toyota Zażółć gęślą Съешь";
  const int W = 640, LH = 20, X = 110; static int H = Sizes.Length * 9 * LH + Sizes.Length * 6;
  static int Y(int s, int w) { return (s * 9 + w) * LH + s * 6 + 15; }
  static string outDir;
  static LOGFONT LF(string f, int px, int w, bool it, byte q) { var l = new LOGFONT(); l.H = -px; l.Weight = w; l.Italic = (byte)(it ? 1 : 0); l.Quality = q; l.Charset = 1; l.Face = f; return l; }
  static void Label(Graphics g, int s, int w) { using (var f = new Font("Arial", 9, GraphicsUnit.Pixel)) g.DrawString(Sizes[s] + "px " + (w + 1) * 100, f, Brushes.Gray, 2, Y(s, w) - 10); }
  static void Gdi(string fam, bool it, string mode, byte q) {
    using (var b = new Bitmap(W, H, PixelFormat.Format24bppRgb)) using (var g = Graphics.FromImage(b)) {
      g.Clear(Color.White); for (int s = 0; s < 6; s++) for (int w = 0; w < 9; w++) Label(g, s, w);
      g.Flush(); IntPtr hb = b.GetHbitmap(), dc = CreateCompatibleDC(IntPtr.Zero), oldb = SelectObject(dc, hb); SetBkMode(dc, 1); SetTextAlign(dc, 24);
      for (int s = 0; s < 6; s++) for (int w = 0; w < 9; w++) {
        var l = LF(fam, Sizes[s], (w + 1) * 100, it, q);
        // GDI shows one family for each weight that is not Regular or Bold.
        if (w != 3 && w != 6 && Families.Contains(fam + " " + WN[w])) l.Face = fam + " " + WN[w];
        IntPtr f = CreateFontIndirect(ref l), o = SelectObject(dc, f);
        if (s == 0 && q == 5) { var sb = new StringBuilder(64); GetTextFace(dc, 64, sb); Check(sb.ToString() == l.Face, "GDI substituted " + l.Face + " with " + sb); Console.WriteLine("GDI {0} {1} {2}: asked '{3}' got '{4}'", fam, it ? "Italic" : "Upright", (w + 1) * 100, l.Face, sb); }
        TextOut(dc, X, Y(s, w), T, T.Length); SelectObject(dc, o); DeleteObject(f);
      }
      GdiFlush(); SelectObject(dc, oldb); using (var r = Image.FromHbitmap(hb)) r.Save(Path.Combine(outDir, Name(fam, it, mode))); DeleteObject(hb);
    } }
  // Stops the run: a substituted font makes the images useless.
  static void Check(bool ok, string message) { if (!ok) throw new Exception(message); }
  static string Name(string fam, bool it, string mode) { return fam.Replace(" ", "") + (it ? "-Italic-" : "-Upright-") + mode + ".png"; }
  static IntPtr fac, coll, interop;
  static void DwInit() { var g = new Guid("b859ee5a-d838-4b5b-a2e8-1adc7d93db48"); Ok(DWriteCreateFactory(0, ref g, out fac)); Ok(V<D1b>(fac, 3)(fac, out coll, 1)); Ok(V<D1>(fac, 17)(fac, out interop)); }
  static IntPtr DwFace(string fam, int w, bool it, bool log) {
    uint i; int e; Ok(V<DFind>(coll, 5)(coll, fam, out i, out e)); if (e == 0) throw new Exception("DWrite: no family " + fam);
    IntPtr f, font, face; Ok(V<DIdx>(coll, 4)(coll, i, out f)); Ok(V<DMatch>(f, 7)(f, w, 5, it ? 2 : 0, out font));
    int got = V<DGet>(font, 4)(font), style = V<DGet>(font, 6)(font), sim = V<DGet>(font, 10)(font);
    Check(!fam.StartsWith("LatoVar") || (got == w && style == (it ? 2 : 0) && sim == 0), "DirectWrite: wrong face for " + fam + " " + w);
    if (log) Console.WriteLine("DW {0} {1}: asked {2} got {3} style {4} sim {5}", fam, it ? "Italic" : "Upright", w, got, style, sim);
    Ok(V<D1>(font, 13)(font, out face)); return face; }
  static void Dw(string fam, bool it, string mode, int rm, float ct, int mm) {
    IntPtr rt, rp; using (var b = new Bitmap(W, H, PixelFormat.Format32bppRgb)) using (var g = Graphics.FromImage(b)) {
      g.Clear(Color.White);
      IntPtr scr = CreateCompatibleDC(IntPtr.Zero); Ok(V<DRt>(interop, 7)(interop, scr, (uint)W, (uint)H, out rt)); Ok(V<DPpd>(rt, 6)(rt, 1f));
      IntPtr mdc = V<DDc>(rt, 4)(rt); PatBlt(mdc, 0, 0, W, H, 0x00FF0062);
      Ok(V<DParams>(fac, 12)(fac, 1.8f, 0.5f, ct, ct > 0 ? 1 : 0, rm, out rp));
      var cps = new uint[T.Length]; for (int i = 0; i < T.Length; i++) cps[i] = T[i];
      var gl = new ushort[T.Length];
      for (int w = 0; w < 9; w++) { IntPtr face = DwFace(fam, (w + 1) * 100, it, mode == "dw-natsym"); Ok(V<DGl>(face, 11)(face, cps, (uint)cps.Length, gl));
        var h = GCHandle.Alloc(gl, GCHandleType.Pinned);
        for (int s = 0; s < 6; s++) { var r = new RUN(); r.Face = face; r.Em = Sizes[s]; r.N = (uint)gl.Length; r.Idx = h.AddrOfPinnedObject(); Ok(V<DDraw>(rt, 3)(rt, X, Y(s, w), mm, ref r, rp, 0, IntPtr.Zero)); }
        h.Free(); }
      IntPtr dc = g.GetHdc(); BitBlt(dc, 0, 0, W, H, mdc, 0, 0, 0x00CC0020); g.ReleaseHdc(dc);
      for (int s = 0; s < 6; s++) for (int w = 0; w < 9; w++) Label(g, s, w);
      b.Save(Path.Combine(outDir, Name(fam, it, mode))); } }
  static HashSet<string> Families = new HashSet<string>();
  static void Main(string[] a) {
    outDir = a[0]; Directory.CreateDirectory(outDir);
    IntPtr dc = CreateCompatibleDC(IntPtr.Zero); var any = LF("", 0, 0, false, 0);
    EnumFontFamiliesEx(dc, ref any, (ref ENUMLF e, IntPtr m, uint t, IntPtr l) => { if (e.lf.Face.StartsWith("LatoVar")) Families.Add(e.lf.Face); return 1; }, IntPtr.Zero, 0);
    Console.WriteLine("GDI families: " + string.Join(" | ", Families)); DwInit();
    foreach (var fam in new[] { "LatoVar", "LatoVar Lite", "Arial" }) foreach (var it in new[] { false, true }) {
      Gdi(fam, it, "gdi-mono", 3); Gdi(fam, it, "gdi-gray", 4); Gdi(fam, it, "gdi-cleartype", 5);
      Dw(fam, it, "dw-gdiclassic", 2, 1f, 1); Dw(fam, it, "dw-natsym", 5, 1f, 0); Dw(fam, it, "dw-natsym-gray", 5, 0f, 0);
    } } }
