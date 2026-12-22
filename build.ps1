$ErrorActionPreference='Stop'
Push-Location -LiteralPath $PSScriptRoot
$fw='C:\Windows\Microsoft.NET\Framework64\v4.0.30319'
$ref=@('/r:System.dll','/r:System.Core.dll','/r:System.Drawing.dll','/r:System.Windows.Forms.dll','/r:Microsoft.CSharp.dll','/r:System.Xaml.dll',"/r:$fw\WPF\WindowsBase.dll","/r:$fw\WPF\PresentationCore.dll","/r:$fw\WPF\PresentationFramework.dll")
& "$fw\csc.exe" /nologo /codepage:65001 /platform:x64 /optimize+ /target:winexe /out:Fx2.exe /resource:View.xaml,View.xaml /win32icon:Fx2.ico $ref Fx2.cs
Pop-Location
if ($LASTEXITCODE) { throw 'Build failed' }

