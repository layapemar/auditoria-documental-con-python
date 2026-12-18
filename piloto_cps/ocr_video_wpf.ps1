$ErrorActionPreference='Stop'
[Console]::InputEncoding=[System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName WindowsBase, PresentationCore, PresentationFramework
$refs=@([Windows.Rect].Assembly.Location,[Windows.Media.MediaPlayer].Assembly.Location,[System.Windows.Application].Assembly.Location,'System.dll','System.Core.dll')
Add-Type -ReferencedAssemblies $refs -TypeDefinition @"
using System;
using System.IO;
using System.Threading;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
public class LocalFrames : IDisposable {
 MediaPlayer p; bool opened=false; Exception problem;
 static void Pump(int milliseconds) {
  DispatcherFrame frame=new DispatcherFrame();
  DispatcherTimer timer=new DispatcherTimer(DispatcherPriority.Background);
  timer.Interval=TimeSpan.FromMilliseconds(milliseconds);
  timer.Tick+=delegate {timer.Stop();frame.Continue=false;};timer.Start();Dispatcher.PushFrame(frame);
 }
 public LocalFrames(string file) {
  p=new MediaPlayer(); p.IsMuted=true;p.Volume=0;p.ScrubbingEnabled=true;
  p.MediaOpened+=delegate {opened=true;};
  p.MediaFailed+=delegate(object sender,ExceptionEventArgs e){problem=e.ErrorException;};
  p.Open(new Uri(file)); p.Play();
  for(int i=0;i<40&&!opened&&problem==null;i++) Pump(200);
  if(problem!=null)throw problem;
  if(!opened||p.NaturalVideoWidth<1)throw new Exception("No se abrio el video");
  p.Pause();Pump(250);
 }
 public double Seconds { get { return p.NaturalDuration.HasTimeSpan ? p.NaturalDuration.TimeSpan.TotalSeconds : 0; } }
 public byte[] Frame(double s) {
  p.Position=TimeSpan.FromSeconds(s);Pump(450);
  int w=Math.Min(1280,p.NaturalVideoWidth), h=(int)((double)w*p.NaturalVideoHeight/p.NaturalVideoWidth);
  if(h<1)throw new Exception("Sin dimensiones de fotograma");
  DrawingVisual v=new DrawingVisual();
  using(DrawingContext dc=v.RenderOpen())dc.DrawVideo(p,new Rect(0,0,w,h));
  var bmp=new RenderTargetBitmap(w,h,96,96,PixelFormats.Pbgra32);
  bmp.Render(v);Pump(75);
  var encoder=new PngBitmapEncoder();encoder.Frames.Add(BitmapFrame.Create(bmp));
  using(var m=new MemoryStream()){encoder.Save(m);return m.ToArray();}
 }
 public void Dispose(){if(p!=null)p.Close();}
}
"@
while($null -ne ($l=[Console]::ReadLine())){
 $clip=$null
 try {
  $req=$l|ConvertFrom-Json
  $clip=[LocalFrames]::new($req.ruta);$dur=$clip.Seconds
  if($dur -le 0){throw 'Duracion no disponible'}
  $cnt=[Math]::Min(24,[Math]::Max(4,[Math]::Ceiling($dur/15)))
  $frames=@(for($i=0;$i -lt $cnt;$i++){
   $at=($i+0.5)*$dur/$cnt
   try{@{s=$at;png=[Convert]::ToBase64String($clip.Frame($at))}}catch{@{s=$at;error=$_.Exception.GetBaseException().Message}}
  })
  $r=@{dur=$dur;frames=$frames}
 } catch {$r=@{error=$_.Exception.GetBaseException().Message}}
 finally{if($null -ne $clip){$clip.Dispose()}}
 [Console]::WriteLine((ConvertTo-Json -Compress -Depth 6 -InputObject $r));[Console]::Out.Flush()
}

