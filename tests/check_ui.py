"""The task page, driven in a hidden window on a throwaway folder.

    python3 tests/check_ui.py [width height] [folder for screenshots]
"""
import shutil

from ui import D, chk, day as d, drive, opened

(D / "Projects").mkdir()
(D/'Tasks.md').write_text(f'''# Tasks

- [ ] Call the dentist 📅 {d(-2)}
- [ ] Draft January plan ⏫ 📅 {d(0)}
- [x] Send rent 📅 {d(0)} ✅ {d(0)}
- [ ] Return [[Gilead]] to Anna 📅 {d(4)}
- [ ] Learn to bake sourdough
- [ ] <img src=x onerror=alert(1)> stays text #home
- [ ] Water the plants 🔁 every week 📅 {d(1)}
- [x] Old one ✅ {d(-3)}
''')
(D/'Projects/House move.md').write_text(f'- [ ] Book a van 📅 {d(30)}\n- [ ] Pack a very long list of things that will certainly need to wrap onto a second line\n')
T=lambda:(D/'Tasks.md').read_text()
cols="return [...document.querySelectorAll('.om-panel')].map(p=>p.querySelectorAll('.om-task').length).join()"
steps=[
 (cols,lambda r:chk('columns '+r,r=='3,2,8,1')),
 ('SHOT','list'),
 ("return String(document.querySelectorAll('img').length)+(document.documentElement.scrollWidth>innerWidth)",lambda r:chk('html is text, no sideways scroll '+r,r=='0false')),
 ("cmd.focus();cmd.value='Buy oats fri !';suggest()",None),
 ("return menu.textContent",lambda r:chk('preview: '+r,'Add “Buy oats”' in r and 'important' in r)),
 ('SHOT','add'),
 ("K(cmd,'Enter')",None),
 ("return $('msg').textContent+cmd.value",lambda r:chk('add: '+r,r=='Added “Buy oats”' and '- [ ] Buy oats ⏫ 📅 ' in T())),
 ("R('dentist').querySelector('input').click()",None),
 ("return $('msg').textContent",lambda r:chk('tick: '+r,f'- [x] Call the dentist 📅 {d(-2)} ✅ {d(0)}' in T())),
 ("$('undo').click()",None),
 ("return $('msg').textContent",lambda r:chk('undo: '+r,'- [ ] Call the dentist' in T())),
 ("R('Water').querySelector('input').click()",None),
 ("return $('msg').textContent+$('msg').className",lambda r:chk('repeat: '+r,'repeats' in r and 'om-late' in r and '- [ ] Water' in T())),
 ("R('sourdough').focus();K(document.activeElement,'Enter')",None),
 ('SHOT','edit'),
 ("const f=document.querySelector('.edit');const i=f.querySelectorAll('input');i[0].value='Bake bread';i[1].value='blah';i[1].oninput();f.requestSubmit()",None),
 ("return document.querySelector('.edit .bad').textContent",lambda r:chk('bad date: '+r,'not a date' in r)),
 (lambda:(D/'Projects/House move.md').open('a').write('- [ ] From Obsidian\n'),'WAIT'),
 ("return String(!!document.querySelector('.edit'))+document.querySelectorAll('.edit input')[0].value",lambda r:chk('editor survives outside change',r=='trueBake bread')),
 ("const f=document.querySelector('.edit');const i=f.querySelectorAll('input');i[1].value='tomorrow';i[1].oninput();f.requestSubmit()",None),
 ("return $('msg').textContent+!!R('From Obsidian')",lambda r:chk('edit: '+r,r.endswith('true') and f'- [ ] Bake bread 📅 {d(1)}' in T())),
 ("R('Book a van').click()",None),
 ("document.querySelector('.edit').requestSubmit()",None),
 ("return $('msg').textContent",lambda r:chk('unchanged save: '+r,r=='Nothing changed')),
 ("R('Gilead').querySelector('a').click();R('Book a van').querySelector('.src').click()",None),
 ("return ''",lambda r:chk('links '+str(opened),opened==['Gilead','Omnia/Projects/House move.md'])),
 ("R('Bake').click()",None),
 ("return String(document.querySelectorAll('.edit').length)+[...document.querySelectorAll('.om-task')].filter(r=>r.textContent.includes('Bake')).length",lambda r:chk('one editor, other copy stays '+r,r=='11')),
 ("closeEdit()",None),
 ("R('Bake').focus();K(document.activeElement,'Delete')",None),
 ("return $('msg').textContent+'|'+document.activeElement.className",lambda r:chk('delete, focus kept: '+r,'Bake' not in T() and 'om-task' in r)),
 # --- things people do quickly, or halfway through something else
 ("cmd.focus();cmd.value='Twice';suggest();K(cmd,'Enter');K(cmd,'Enter')",None),
 ("return ''",lambda r:chk('double Enter adds once',T().count('Twice')==1)),
 ("cmd.value='Milk fri';window.P=suggest()",None),
 ("K(cmd,'ArrowDown');cmd.value='Milk fri and eggs';cmd.oninput();K(cmd,'Enter')",None),
 ("return ''",lambda r:chk('Enter adds what is typed now','Milk fri and eggs' in T() and '- [ ] Milk fri\n' not in T())),
 ("cmd.blur();const c=R('dentist').querySelector('input');c.click();c.click()",None),
 ("return $('msg').className+$('msg').textContent",lambda r:chk('double click on a tick: '+r,'om-late' not in r and '[x] Call the dentist' in T())),
 ("R('sourdough')||R('Twice').click()",None),
 ("const i=document.querySelectorAll('.edit input');i[0].value='Half typed';i[0].focus();i[0].setSelectionRange(4,4);R('Draft').querySelector('input').click()",None),
 ("const i=document.querySelectorAll('.edit input');return [i[0]?.value,document.activeElement===i[0],i[0]?.selectionStart,R('Draft').querySelector('input').checked,document.querySelectorAll('.edit').length].join()",lambda r:chk('tick another task while editing: '+r,r=='Half typed,true,4,true,1')),
 ("document.querySelector('.edit').requestSubmit()",None),
 ("return document.activeElement.className+document.activeElement.textContent",lambda r:chk('focus returns to the saved row: '+r,'- [ ] Half typed' in T() and 'om-task' in r and 'Half typed' in r)),
 ("R('Gilead').click()",None),
 ("const i=document.querySelectorAll('.edit input');window.was=i[1].value;i[1].value=i[1].value+' ';i[1].oninput();document.querySelector('.edit').requestSubmit()",None),
 ("return was+'|'+(document.querySelector('.edit .bad')?.textContent||'saved')",lambda r:chk('the date shown can be typed back: '+r,r.endswith('saved'))),
 ("editing&&closeEdit()",None),
 ("window.node=document.querySelector('.om-task')",None),
 (lambda:(D/'Tasks.md').touch(),'WAIT'),
 ("return String(node.isConnected)",lambda r:chk('nothing new, nothing redrawn',r=='true')),
 (lambda:(D/'Tasks.md').write_text(T().replace('Half typed','Outside')),'WAIT'),
 ("return String(!!R('Outside'))",lambda r:chk('outside edit appears',r=='true')),
 ("R('Outside').click()",None),
 ("const i=document.querySelectorAll('.edit input');i[0].value='My words';i[0].focus()",None),
 (lambda:(D/'Tasks.md').write_text(T().replace('Outside','Reworded')),'WAIT'),
 ("const f=document.querySelector('.edit');return [f.querySelector('input').value,f.querySelector('.bad').textContent,!!R('Reworded')].join('|')",lambda r:chk('reworded while editing: '+r,r.startswith('My words|This task was changed') and r.endswith('true'))),
 ("document.querySelector('.edit').requestSubmit()",None),
 ("closeEdit()",None),
 ("return document.querySelectorAll('.edit').length+''",lambda r:chk('no overwrite, editor closes',r=='0' and 'Reworded' in T() and 'My words' not in T())),
 ("cmd.value='Still works';submit()",None),
 ("return ''",lambda r:chk('can still add afterwards','Still works' in T())),
 (lambda:(D/'bad.md').write_bytes(b'\xff\xfe'),'WAIT'),
 ("return $('msg').textContent",lambda r:chk('unreadable note: '+r,'bad.md' in r)),
 (lambda:(D/'bad.md').unlink(),'WAIT'),
 ("return $('msg').textContent",lambda r:chk('warning clears: '+r,r=='')),
 (lambda:(D/'Many.md').write_text(''.join(f'- [ ] Many {i} 📅 {d(i%40)}\n' for i in range(2000))),'WAIT'),
 ("const a=performance.now();draw();document.body.offsetHeight;return String(Math.round(performance.now()-a))",lambda r:chk('2000 tasks draw in '+r+' ms',r.isdigit() and int(r)<1000)),
 (lambda:(D/'Many.md').unlink(),'WAIT'),
 ("location='https://example.com'",None),
 ("return location.protocol",lambda r:chk('stays on page',r=='file:')),
 ("$('theme').click()",None),
 ('SHOT','day'),
 (lambda:shutil.move(D,D.parent/'Gone'),'WAIT'),
 ("return $('main').textContent",lambda r:chk('missing: '+r[:40],'is missing' in r)),
 (lambda:shutil.move(D.parent/'Gone',D),'WAIT'),
 (cols,lambda r:chk('recovers '+r,r.count(',')==3)),
]
drive(steps)
