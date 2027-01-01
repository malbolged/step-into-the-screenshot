"""stores every document LibreOffice has open; prints {window title: file path}.
With "finish", a half-typed cell is entered first, exactly as pressing Save would."""
import json, os, sys, uno, unohelper
from com.sun.star.beans import PropertyValue
out = {}
try:
    c = uno.getComponentContext(); r = c.ServiceManager.createInstanceWithContext('com.sun.star.bridge.UnoUrlResolver', c)
    x = r.resolve('uno:pipe,name=desk;urp;StarOffice.ComponentContext'); d = x.ServiceManager.createInstanceWithContext('com.sun.star.frame.Desktop', x)
    e = d.Components.createEnumeration(); n = 1
    while e.hasMoreElements():
        m = e.nextElement()
        if not hasattr(m, 'hasLocation'): continue
        try:
            if m.hasLocation():
                if 'finish' in sys.argv: x.ServiceManager.createInstanceWithContext('com.sun.star.frame.DispatchHelper', x).executeDispatch(m.CurrentController.Frame, '.uno:Save', '', 0, (PropertyValue('SynchronMode', 0, True, 0),))
                m.store()
            else:
                ext = '.ods' if m.supportsService('com.sun.star.sheet.SpreadsheetDocument') else '.odt' if m.supportsService('com.sun.star.text.TextDocument') else '.odp'
                while os.path.exists('/home/sam/Untitled %d%s' % (n, ext)): n += 1
                m.storeAsURL(unohelper.systemPathToFileUrl('/home/sam/Untitled %d%s' % (n, ext)), ())
        except Exception as err: out['!' + str(m.Title)] = str(err)[:80]; continue
        out[m.Title] = unohelper.fileUrlToSystemPath(m.URL)
except Exception: pass
print(json.dumps(out))
