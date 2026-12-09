import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent

class Publicacion(unittest.TestCase):
    def test_misma_interfaz(self):
        panel = (ROOT/'panel.html').read_text(encoding='utf8')
        self.assertEqual(panel.replace('const DEMO = false','const DEMO = true'),
                         __import__('re').sub(r'<meta name="claude:search"[^>]*>', '', (ROOT/'INBEEBOX_Demo.html').read_text(encoding='utf8')))

    def test_demo(self):
        if not os.getenv('BEE_TEST_BROWSER'):
            self.skipTest('Configura BEE_TEST_BROWSER y Playwright')
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b = pw.chromium.launch(executable_path=os.environ['BEE_TEST_BROWSER'],args=['--disable-gpu'])
            p = b.new_page()
            errors=[]
            p.on('pageerror',lambda e:errors.append(str(e)))
            p.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
            p.add_init_script('window.testNow=1700000000000; Date.now=()=>window.testNow')
            p.goto((ROOT/'INBEEBOX_Demo.html').as_uri())
            p.wait_for_selector('#body')
            def ages(t):
                return p.evaluate("""t=>{window.testNow=1700000000000+t*1000;
                return Object.fromEntries(simulate('status',{}).nodes.map(n=>[n.node,n.seconds]))}""",t)
            self.assertEqual(ages(0),dict(portatil=6,movil=18,estudio=145))
            self.assertEqual(ages(20),dict(portatil=26,movil=8,estudio=165))
            self.assertEqual(ages(120),dict(portatil=6,movil=18,estudio=265))
            p.evaluate("simulate('pulse',{node:'propio'})")
            self.assertEqual(ages(220)['propio'],100)
            p.evaluate('refresh()')
            self.assertIn('Sin señal reciente',p.locator('#body').inner_text())
            self.assertNotIn('propio',ages(86520))
            name='x" onmouseover="alert(1)'
            p.evaluate("""n=>{demoData.channels.push({name:n,total:0,unread:0});draw()}""",name)
            self.assertEqual(p.locator('[onmouseover]').count(),0)
            target=p.locator('button[data-a^="ch-"]').last
            self.assertEqual(target.get_attribute('data-a'),'ch-'+name)
            target.click()
            self.assertEqual(p.evaluate('channel'),name)
            self.assertEqual(errors,[])
            b.close()
