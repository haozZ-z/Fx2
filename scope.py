"""Foreground application policy shared by the listener and poller."""
from dataclasses import dataclass
from pathlib import Path

PROTECTED=frozenset(('credentialuibroker.exe','consent.exe','logonui.exe',
                     'keepass.exe','keepassxc.exe','1password.exe','bitwarden.exe',
                     'dashlane.exe','lastpass.exe','nordpass.exe','protonpass.exe',
                     'textinputhost.exe','chsime.exe','lockapp.exe'))

def executable(s):
    s=s.strip().casefold()
    return len(s)>4 and s.endswith('.exe') and not any(c in s for c in '/\\:*?"<>|\r\n')

@dataclass(frozen=True)
class Scope:
    global_mode: bool=True
    included: frozenset=frozenset({'notepad.exe'})
    excluded: frozenset=frozenset()

    def __contains__(self,name):
        name=name.casefold()
        return (executable(name) and name not in PROTECTED and name not in self.excluded
                and (self.global_mode or name in self.included))

    @classmethod
    def read(cls,path):
        if not path.exists(): return cls()
        rows={line.strip().casefold() for line in path.read_text(encoding='utf-8-sig').splitlines()
              if line.strip() and not line.lstrip().startswith('#')}
        return cls('*' in rows,frozenset(x for x in rows if executable(x) and not x.startswith('!')),
                   frozenset(x[1:] for x in rows if x.startswith('!') and executable(x[1:])))

    def save(self,path):
        lines=(['*'] if self.global_mode else [])+sorted(self.included)+['!'+n for n in sorted(self.excluded)]
        temp=path.with_suffix('.txt.tmp')
        temp.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        temp.replace(path)

    def summary(self):
        if self.global_mode:
            return '全局启用  ·  已排除敏感应用'+(f'及 {len(self.excluded)} 个自选应用' if self.excluded else '')
        return '仅指定应用  ·  '+', '.join(sorted(self.included-self.excluded-PROTECTED))
