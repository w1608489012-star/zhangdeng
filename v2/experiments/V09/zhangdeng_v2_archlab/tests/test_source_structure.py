import pathlib, unittest, json, xml.etree.ElementTree as ET, re
P=pathlib.Path(__file__).resolve().parents[1]
class StaticStructure(unittest.TestCase):
 def test_winui_xaml_xml_valid(self):
  for fname in ['App.xaml','MainWindow.xaml','ZhangdengArchLab.csproj']:
   ET.parse(P/'winui3_net10'/fname)
 def test_winui_events_all_declared(self):
  xml=(P/'winui3_net10'/'MainWindow.xaml').read_text(encoding='utf-8')
  cs=(P/'winui3_net10'/'MainWindow.xaml.cs').read_text(encoding='utf-8')
  names=set(re.findall(r'Click="(\w+)"|SelectionChanged="(\w+)"|TextChanged="(\w+)"',xml))
  for group in names:
   for handler in group:
    if handler:self.assertIn(' '+handler+'(',cs)
 def test_winui_no_filesystem_actions(self):
  s=(P/'winui3_net10'/'DemoState.cs').read_text(encoding='utf-8')
  for dangerous in ['File.Move(', 'File.Delete(', 'File.Replace(', 'Process.Start(', 'Directory.Delete(']:
   self.assertNotIn(dangerous,s)
 def test_tauri_config(self):
  c=json.loads((P/'tauri_rust_ts'/'src-tauri'/'tauri.conf.json').read_text(encoding='utf-8'))
  self.assertFalse(c['bundle']['active'])
  caps=json.loads((P/'tauri_rust_ts'/'src-tauri'/'capabilities'/'default.json').read_text(encoding='utf-8'))
  self.assertEqual(caps['permissions'],['core:default'])
 def test_tauri_is_embedded_fixture_only(self):
  s=(P/'tauri_rust_ts'/'src-tauri'/'src'/'lib.rs').read_text(encoding='utf-8')
  self.assertIn('include_str!',s)
  for danger in ['std::fs::rename','std::fs::remove_file','Command::new','shell::']:
   self.assertNotIn(danger,s)
 def test_four_pages_all_prototypes(self):
  for path in [P/'qt_quick_pyside6'/'Main.qml',P/'winui3_net10'/'MainWindow.xaml',P/'tauri_rust_ts'/'src'/'main.ts']:
   s=path.read_text(encoding='utf-8')
   for name in ['首页','工作空间','文件工具','设置中心']:
    self.assertIn(name,s,f'{path} missing {name}')
 def test_fixture_schema(self):
  data=json.loads((P/'common'/'fixture.json').read_text(encoding='utf-8'))
  self.assertEqual(data['fixture_version'],'1.0')
  self.assertEqual(data['cancel_case']['unknown'],1)
if __name__=='__main__':unittest.main()
