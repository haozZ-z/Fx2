using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Markup;
using System.Windows.Threading;
using System.Reflection;
using Microsoft.Win32;
using Forms=System.Windows.Forms;
using Shape=System.Windows.Shapes;
using Path=System.IO.Path;

class Fx2 {
    static string folder=AppDomain.CurrentDomain.BaseDirectory;
    static string exe=Assembly.GetExecutingAssembly().Location;
    static string prefs=Path.Combine(folder,"settings.txt");
    const string runKey=@"Software\Microsoft\Windows\CurrentVersion\Run";
    static string startCommand="\""+exe+"\" --tray";
    static string[] langs={"ru","en","de","fr","ja"};
    static string[] names={"俄语","英语","德语","法语","日语"};
    static string[][] phrases={
        new[]{"你好呀！","Приве́т!","Hello!","Hallo!","Salut !","こんにちは！"},
        new[]{"早上好。","До́брое у́тро!","Good morning!","Guten Morgen!","Bonjour !","おはよう！"},
        new[]{"要加油呀。","У тебя́ полу́чится!","You’ve got this!","Du schaffst das!","Tu vas y arriver !","頑張ってね！"},
        new[]{"明天见！","До за́втра!","See you tomorrow!","Bis morgen!","À demain !","また明日！"},
        new[]{"我想你了。","Я скуча́ю по тебе́.","I miss you.","Du fehlst mir.","Tu me manques.","会いたいな。"},
        new[]{"晚安，做个好梦。","Сла́дких снов!","Sweet dreams!","Träum schön!","Fais de beaux rêves !","いい夢を見てね。"},
        new[]{"谢谢你。","Спаси́бо!","Thank you!","Danke schön!","Merci !","ありがとう！"},
        new[]{"一起去散步吧。","Дава́й погуля́ем!","Let’s take a walk.","Gehen wir spazieren!","Allons nous promener !","散歩に行こう。"},
        new[]{"我爱你。","Я люблю́ тебя́.","I love you.","Ich liebe dich.","Je t’aime.","愛してる。"}
    };
    // Name, three stops, accent, swatch, secondary text, main text, floating surface
    static string[][] themes={
        "桃雾 FFF4EF FFC9CF E0DCFF AC3959 F77891 6F4658 332233 FFF6F8".Split(' '),
        "海盐 EFFAFF AFDCFF DDDFFF 205BB1 57A8FB 3D5572 172B4C F3F9FF".Split(' '),
        "青柚 F6FFE9 A8E8CF CCE8FA 126B62 36BE9F 305850 153832 EFFFF9".Split(' '),
        "鸢尾 FBF4FF D6C1FF EABEE3 6940AA A282EA 59466D 312047 FAF5FF".Split(' '),
        "云白 FFFFFF E5E5E5 F7F7F7 242424 FFFFFF 555555 151515 FAFAFA".Split(' '),
        "墨黑 242426 363638 121214 D5D5D9 181819 C7C7CB FAFAFA 252527".Split(' ')
    };
    Window win;
    T UI<T>(string id) where T:class {return (T)win.FindName(id);}
    Button B(string id){return UI<Button>(id);}
    TextBlock T(string id){return UI<TextBlock>(id);}
    CheckBox live,login;
    Forms.NotifyIcon tray;
    Forms.ToolStripMenuItem toggle;
    Process engine;
    int lang,theme,day=DateTime.Today.DayOfYear%8;
    bool ready,failed,closing,manual,cpu;
    bool testing=false;
    DispatcherTimer syncTimer;
    Button[] tabs=new Button[5],dots=new Button[6];
    static Color C(string s){return (Color)ColorConverter.ConvertFromString("#"+s);}
    static SolidColorBrush Brush(string s){return new SolidColorBrush(C(s));}
    bool Enabled {get{return live.IsChecked==true;}}
    public Fx2(){
        using(var f=Assembly.GetExecutingAssembly().GetManifestResourceStream("View.xaml"))
            win=(Window)XamlReader.Load(f);
        win.Icon=BitmapFrame.Create(new Uri(Path.Combine(folder,"Fx2.ico")));
        if(SystemParameters.WorkArea.Height<win.Height) {
            double ratio=SystemParameters.WorkArea.Height/win.Height;
            win.Height*=ratio;win.Width*=ratio;
        }
        UI<Image>("fox").Source=new BitmapImage(new Uri(Path.Combine(folder,"art/star.png")));
        UI<FrameworkElement>("drag").MouseLeftButtonDown+=(o,e)=>win.DragMove();
        live=UI<CheckBox>("live"); login=UI<CheckBox>("login");
        login.IsChecked=GetLogin();
        login.Click+=(o,e)=>SetLogin();
        live.Click+=(o,e)=>Switch();
        B("next").Click+=(o,e)=>{day=(day+1)%8;manual=true;Phrase();};
        UI<Image>("fox").MouseLeftButtonDown+=(o,e)=>{day=8;manual=true;Phrase();};
        B("minimize").Click+=(o,e)=>win.WindowState=WindowState.Minimized;
        B("hide").Click+=(o,e)=>Hide();
        B("quit").Click+=(o,e)=>Quit();
        B("scope").Click+=(o,e)=>Scope();
        win.Closing+=(o,e)=>{if(!closing){e.Cancel=true;Hide();}};
        win.KeyDown+=(o,e)=>{if(e.Key==Key.Escape)Hide(); if(e.Key==Key.F2){day=8;manual=true;Phrase();}};
        win.Activated+=(o,e)=>{if(!manual){day=DateTime.Today.DayOfYear%8;Phrase();}login.IsChecked=GetLogin();};

        for(int i=0;i<tabs.Length;i++){
            int j=i; Button b=tabs[i]=new Button{Content=names[i],FontSize=13,Padding=new Thickness(0)};
            b.Click+=(o,e)=>{lang=j;Language();Save();Send();};
            UI<Panel>("languages").Children.Add(b);
        }
        for(int i=0;i<dots.Length;i++){
            int j=i;
            var b=dots[i]=new Button{ToolTip=themes[i][0],Width=34,Height=34,Padding=new Thickness(0)};
            System.Windows.Automation.AutomationProperties.SetName(b,themes[i][0]);
            b.Click+=(o,e)=>{theme=j;Theme(true);Save();Send();};
            UI<Panel>("colors").Children.Add(b);
        }
        try{
            string[] v=File.ReadAllText(prefs).Trim().Split(' ');
            lang=Math.Max(0,Array.IndexOf(langs,v[0]));
            theme=Math.Max(0,Array.FindIndex(themes,s=>s[0]==v[1]));
            live.IsChecked=v.Length<3||v[2]!="0";
        }catch{}
        Theme(false);
    }
    void Phrase(){
        T("daily").Text=(day==8?"悄悄话":"每日一句")+"   ·   "+names[lang];
        T("meaning").Text=phrases[day][0];
        T("phrase").Text=phrases[day][lang+1];
        var v=(Viewbox)T("phrase").Parent;
        v.Width=double.NaN;v.MaxWidth=219;
        v.Height=46;
    }
    void Language(){
        for(int i=0;i<tabs.Length;i++){
            tabs[i].SetResourceReference(Control.BackgroundProperty,i==lang?"selected":"transparent");
            tabs[i].SetResourceReference(Control.ForegroundProperty,i==lang?"ink":"sub");
            tabs[i].FontWeight=i==lang?FontWeights.SemiBold:FontWeights.Normal;
            tabs[i].ToolTip=i==lang?"当前 · "+names[i]:names[i];
        }
        Phrase();
        Status();
    }
    void Theme(bool animate){
        var set=themes[theme];
        bool night=theme==5;
        string[] keys={"ink","sub","accent","glass","line","edge","soft","selected","transparent"};
        string[] val={set[7],set[6],set[4],night?"C4222225":"BAFFFFFF",night?"24FFFFFF":"150D1025",night?"43FFFFFF":"E8FFFFFF",night?"32FFFFFF":"9CFFFFFF",night?"68686C":"FFFFFF","00000000"};
        bool tween=animate&&SystemParameters.ClientAreaAnimation;
        for(int i=0;i<keys.Length;i++){
            var old=win.Resources[keys[i]] as SolidColorBrush;
            var now=Brush(val[i]);
            if(tween&&old!=null)now.BeginAnimation(SolidColorBrush.ColorProperty,Fade(old.Color,now.Color));
            win.Resources[keys[i]]=now;
        }
        win.Resources["knob"]=Brush(night?"222224":"FFFFFF");
        var bloom=UI<Border>("bloom");
        double prev=bloom.Opacity;
        bloom.BeginAnimation(UIElement.OpacityProperty,null);
        bloom.Opacity=night?.075:1;
        if(tween)bloom.BeginAnimation(UIElement.OpacityProperty,new DoubleAnimation(prev,bloom.Opacity,TimeSpan.FromMilliseconds(410)));
        var shell=UI<Border>("shell");
        var bg=((LinearGradientBrush)shell.Background).CloneCurrentValue();
        for(int i=0;i<3;i++){
            var stop=bg.GradientStops[i];Color old=stop.Color;stop.Color=C(set[i+1]);

            if(tween)stop.BeginAnimation(GradientStop.ColorProperty,Fade(old,stop.Color));
        }
        shell.Background=bg;
        T("themeName").Text=set[0];
        for(int i=0;i<dots.Length;i++){
            var sw=new Border{CornerRadius=new CornerRadius(14),Width=27,Height=27,Background=Brush(themes[i][5]),BorderBrush=Brush("26000000"),BorderThickness=new Thickness(1)};
            if(i==theme)sw.Child=new Shape.Path{Data=Geometry.Parse("M0,5 L4,9 L12,0"),Stroke=Brush(i==4?"222222":"FFFFFF"),StrokeThickness=2.3,StrokeLineJoin=PenLineJoin.Round,StrokeStartLineCap=PenLineCap.Round,StrokeEndLineCap=PenLineCap.Round,HorizontalAlignment=HorizontalAlignment.Center,VerticalAlignment=VerticalAlignment.Center};
            dots[i].Content=sw;
            dots[i].BorderBrush=i==theme?Brush(set[7]):Brush("00000000");
        }
        Language();
    }
    static ColorAnimation Fade(Color a,Color b){return new ColorAnimation(a,b,TimeSpan.FromMilliseconds(410)){EasingFunction=new CubicEase{EasingMode=EasingMode.EaseInOut},FillBehavior=FillBehavior.Stop};}
    void Save(){
        if(testing)return;
        try{File.WriteAllText(prefs,langs[lang]+" "+themes[theme][0]+" "+(Enabled?"1":"0"));}
        catch{T("source").Text="设置未保存，请移到可写目录";}
    }
    bool GetLogin(){
        try{using(var k=Registry.CurrentUser.OpenSubKey(runKey))return k!=null&&(string)k.GetValue("Fx2")==startCommand;}catch{return false;}
    }
    void SetLogin(){
        try{
            using(var k=Registry.CurrentUser.CreateSubKey(runKey)){
                var prev=(string)k.GetValue("Fx2");
                if(prev!=null&&prev!=startCommand)throw new Exception("其他目录已有 Fx2 启动项。请先在原目录关闭自启。");
                if(login.IsChecked==true)k.SetValue("Fx2",startCommand);else k.DeleteValue("Fx2",false);
            }
        }catch(Exception ex){MessageBox.Show(win,ex.Message,"Fx2");}
        login.IsChecked=GetLogin();
    }
    void Scope(){
        string file=Path.Combine(folder,"apps.txt");
        var popup=new Window{Title="Fx2 · 应用范围",Owner=win,Width=385,Height=342,ResizeMode=ResizeMode.NoResize,WindowStartupLocation=WindowStartupLocation.CenterOwner,FontFamily=win.FontFamily,FontSize=14,Background=Brush(themes[theme][8]),Foreground=Brush(themes[theme][7])};
        var col=new StackPanel{Margin=new Thickness(22)};popup.Content=col;
        col.Children.Add(new TextBlock{Text="每行一个程序名。* 代表全部应用。\\n!example.exe 表示排除，排除项优先。".Replace("\\n","\n"),Margin=new Thickness(0,0,0,12)});
        var box=new TextBox{AcceptsReturn=true,Height=146,Text=String.Join(Environment.NewLine,File.ReadAllLines(file).Where(x=>!x.StartsWith("#"))),Padding=new Thickness(8),VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Background=popup.Background,Foreground=popup.Foreground};
        col.Children.Add(box);
        var apply=new Button{Content="保存并应用",Height=36,Margin=new Thickness(0,13,0,0)};
        apply.Click+=(o,e)=>{
            string[] lines=box.Text.Split('\n').Select(x=>x.Trim().ToLowerInvariant()).Where(x=>x.Length>0).ToArray();
            if(!lines.Any(x=>x=="*"||(!x.StartsWith("!")&&!lines.Contains("!"+x)))||lines.Any(x=>x!="*"&&(!x.EndsWith(".exe")||x.IndexOfAny(Path.GetInvalidFileNameChars())>=0))){MessageBox.Show(popup,"请填写 * 或有效的程序名，例如 notepad.exe。");return;}
            try{File.WriteAllLines(file,lines);Write("reload");popup.Close();}catch(Exception ex){MessageBox.Show(popup,ex.Message);}
        };
        col.Children.Add(apply);popup.ShowDialog();
    }


    void Write(string value){
        try{if(engine!=null&&!engine.HasExited)engine.StandardInput.WriteLine(value);}catch(IOException){}catch(InvalidOperationException){}
    }
    void Send(){
        string[] s=themes[theme];Write("set "+langs[lang]+" "+(Enabled?"1":"0")+" "+s[8]+" "+s[7]+" "+s[4]+" "+(theme==5?"525257":"D2CDD6"));
    }
    void Status(){
        string text=failed?"未连接":!Enabled?"已暂停":!ready?"模型加载中":"伴读中";
        T("state").Text=text;
        T("source").Text=failed?"重新开启伴读以重试":(ready||!Enabled)?"Hy-MT2   ·   本机翻译":"Hy-MT2   ·   正在准备";
        UI<Shape.Ellipse>("dot").Fill=Brush(failed?"D74737":!Enabled?"929098":ready?"23AE79":"D99031");
        if(tray!=null){
            tray.Text="Fx2 · "+names[lang]+" · "+text;
            toggle.Text=Enabled?"暂停伴读":"继续伴读";
        }
    }
    void Switch(){
        if(Enabled&&(failed||engine==null)){Stop();Start(false);}
        Save();Send();Status();
    }
    void Start(bool fallback){
        cpu=fallback;failed=false;ready=false;Status();
        var p=new Process();
        p.StartInfo=new ProcessStartInfo(Path.Combine(folder,"runtime/python.exe"),"-B -X utf8 -u worker.py"+(cpu?" --cpu":"")){
            WorkingDirectory=folder,UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true
        };
        p.OutputDataReceived+=(o,e)=>{
            if(e.Data==null)return;
            win.Dispatcher.BeginInvoke(new Action(()=>{
                if(p!=engine||closing)return;
                if(e.Data=="ready"){ready=true;Send();}
                else if(e.Data=="reader_error"){failed=true;live.IsChecked=false;}
                Status();
            }));
        };
        p.ErrorDataReceived+=(o,e)=>{};
        p.EnableRaisingEvents=true;
        p.Exited+=(o,e)=>win.Dispatcher.BeginInvoke(new Action(()=>{
            if(p!=engine||closing)return;
            engine=null;p.Dispose();
            if(!fallback){Start(true);return;}
            failed=true;ready=false;live.IsChecked=false;
            Status();Restore();
        }));
        try{
            engine=p;p.Start();p.BeginOutputReadLine();p.BeginErrorReadLine();Send();
        }catch{
            engine=null;p.Dispose();failed=true;live.IsChecked=false;Status();Restore();
        }
    }
    void Stop(){
        var p=engine;if(p==null)return;
        Write("exit");engine=null;
        try{p.StandardInput.Close();if(!p.WaitForExit(1700))p.Kill();}catch{}
        p.Dispose();
    }
    void Restore(){
        if(closing)return;
        win.Show();win.WindowState=WindowState.Normal;win.Activate();
    }
    void Hide(){if(tray!=null&&tray.Visible)win.Hide();else win.WindowState=WindowState.Minimized;}
    void Quit(){
        if(closing)return;
        closing=true;
        if(syncTimer!=null)syncTimer.Stop();
        if(tray!=null){tray.Visible=false;tray.Dispose();}
        win.Hide();Stop();win.Close();Application.Current.Shutdown();
    }
    void Tray(){
        try{
            tray=new Forms.NotifyIcon{Icon=new System.Drawing.Icon(Path.Combine(folder,"Fx2.ico"),32,32)};
            var menu=new Forms.ContextMenuStrip();
            menu.Items.Add("打开 Fx2",null,(o,e)=>Restore());
            toggle=new Forms.ToolStripMenuItem("暂停伴读");
            toggle.Click+=(o,e)=>{live.IsChecked=!Enabled;Switch();};
            menu.Items.Add(toggle);
            menu.Items.Add("退出 Fx2",null,(o,e)=>Quit());
            tray.ContextMenuStrip=menu;
            tray.MouseClick+=(o,e)=>{if(e.Button==Forms.MouseButtons.Left)Restore();};
            tray.Visible=true;
        }catch{if(tray!=null)tray.Dispose();tray=null;}
    }
    static void Shortcut(){
        string dest=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"Fx2.lnk");
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic sc=shell.CreateShortcut(dest);
        if(File.Exists(dest)&&!String.Equals(sc.TargetPath,exe,StringComparison.OrdinalIgnoreCase))
            throw new IOException("桌面已存在其他 Fx2 快捷方式。");
        sc.TargetPath=exe;sc.WorkingDirectory=folder;sc.Description="Fx2 · 本机翻译";sc.IconLocation=Path.Combine(folder,"Fx2.ico")+",0";sc.Save();
        if(!File.Exists(dest))throw new IOException("无法写入桌面。");
    }
    void Run(string[] args,EventWaitHandle signal){
        Tray();
        if(!args.Contains("--tray")||tray==null)Restore();
        else {win.ShowInTaskbar=false;win.Show();win.Hide();win.ShowInTaskbar=true;}
        if(!args.Contains("--tray")&&!File.Exists(Path.Combine(folder,".desktop"))){
            try{Shortcut();File.WriteAllText(Path.Combine(folder,".desktop"),"1");}catch(Exception ex){MessageBox.Show("无法创建桌面快捷方式，可直接双击 Fx2.exe。\n"+ex.Message,"Fx2");}
        }
        syncTimer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(350)};
        syncTimer.Tick+=(o,e)=>{if(signal.WaitOne(0))Restore();};
        syncTimer.Start();if(Enabled)Start(false);else Status();
        Application.Current.SessionEnding+=(o,e)=>{closing=true;Stop();};
        Application.Current.Run();
    }
#if TEST
    void LiveCheck(){
        testing=true;win.Show();
        Tray();
        Start(false);
        int ticks=0;
        syncTimer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(500)};
        syncTimer.Tick+=(o,e)=>{
            ticks++;
            if(ticks<=6){dots[ticks%6].RaiseEvent(new RoutedEventArgs(Button.ClickEvent));tabs[ticks%5].RaiseEvent(new RoutedEventArgs(Button.ClickEvent));}
            if(ticks==7){live.IsChecked=false;Switch();}
            if(ticks==9){live.IsChecked=true;Switch();}
            if((ticks>=15&&ready)||failed||ticks>80){
                File.WriteAllText(Path.Combine(folder,"../work/livecheck.txt"),T("state").Text+" "+T("phrase").Text+" "+T("themeName").Text+" "+ticks);
                Quit();
            }
        };syncTimer.Start();Application.Current.Run();
    }
    void Preview(){
        win.Show();ready=true;live.IsChecked=true;lang=0;day=0;
        int[] selection={0,1,2,3,4,5};
        foreach(int n in selection){
            theme=n;Theme(false);win.UpdateLayout();
            var target=new RenderTargetBitmap(744,873,144,144,PixelFormats.Pbgra32);
            target.Render(UI<Border>("shell"));
            var png=new PngBitmapEncoder();png.Frames.Add(BitmapFrame.Create(target));
            using(var f=File.Create(Path.Combine(folder,"../work/Fx2-"+n+".png")))png.Save(f);
        }
        lang=2;Language();
        if(lang!=2||T("phrase").Text!="Hallo!")throw new Exception("lang");
        win.Close();
    }
#endif
    [STAThread] public static int Main(string[] args){
        try{
            if(args.Contains("--shortcut")){Shortcut();return 0;}
            using(var signal=new EventWaitHandle(false,EventResetMode.AutoReset,@"Local\Fx2.Show.Personal.1"))
            using(var guard=new Mutex(false,@"Local\Fx2.Resident.Personal.1")){
                bool owns;
                try{owns=guard.WaitOne(0);}catch(AbandonedMutexException){owns=true;}
                if(!owns){signal.Set();return 0;}
                var app=new Application{ShutdownMode=ShutdownMode.OnExplicitShutdown};
                var fx=new Fx2();
#if TEST
                if(args.Contains("--livecheck")){fx.LiveCheck();return 0;}
                if(args.Contains("--preview")){fx.Preview();return 0;}
#endif
                fx.Run(args,signal);
                guard.ReleaseMutex();
            }
            return 0;
        }catch(Exception e){
#if TEST
            File.WriteAllText(Path.Combine(folder,"../work/error.txt"),e.ToString());
#else
            if(!args.Contains("--shortcut"))MessageBox.Show(e.GetBaseException().Message,"Fx2");
#endif
            return 1;
        }
    }
}
