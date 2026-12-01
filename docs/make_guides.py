"""Builds the two short installation guides (docs/Installation-Guide.pdf, docs/Telepitesi-utmutato.pdf).

The PDFs are generated from the HTML below with Qt, so edit the text here and run:

    python docs/make_guides.py

Keep the content in step with README.md / README.hu.md (Requirements, Installation, First start,
Usage, Keyboard shortcuts, Known limitations).
"""

import sys
from pathlib import Path

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QFont, QGuiApplication, QPageLayout, QPageSize, QPdfWriter, QTextDocument

DOCS = Path(__file__).resolve().parent
REPO_URL = "https://github.com/VibePrompting/prompt-buddy"

CSS = """
body { color: #222; }
h1 { color: #2b3a7a; font-size: 20pt; margin-bottom: 0; }
p.sub { color: #6a76a8; font-size: 12pt; margin-top: 2px; }
h2 { color: #2b3a7a; font-size: 13pt; margin-top: 12px; margin-bottom: 6px; }
code, pre { font-family: Consolas, 'Courier New', monospace; background: #eef0f6; }
pre { background: #eef0f6; padding: 4px; }
p.note { background: #fff6dc; }
th { color: #2b3a7a; text-align: left; padding: 3px 10px 3px 0; }
td { padding: 3px 10px 3px 0; }
"""

EN = {
    "file": "Installation-Guide.pdf",
    "title": "Prompt Buddy – Installation guide",
    "html": f"""
<h1>Prompt Buddy</h1>
<p class="sub">Quick installation and usage guide · Windows 10/11</p>
<p>Prompt Buddy is a prompt assistant that sits on top of the input box of <b>Claude</b> or
<b>ChatGPT</b>: it scores your prompt, asks clarifying questions, proposes fixes, completes your
sentence, and in Claude Code suggests the skills you have installed. It does not modify the Claude or
ChatGPT apps. No administrator rights needed.</p>

<h2>1. What you need</h2>
<ul>
<li><b>Windows 10 or 11</b></li>
<li><b>Python 3.14</b> (you install it in the next step)</li>
<li><b>An API key</b> for the AI features, one of: <b>Anthropic</b> (<code>console.anthropic.com</code>),
<b>OpenAI</b> (<code>platform.openai.com</code>) or any <b>OpenAI-compatible</b> endpoint (a local
Ollama needs no key). Without a key only offline mode works. The provider bills the API use; a
ChatGPT Plus subscription does not include it.</li>
<li>Recommended: an <b>Obsidian vault</b> folder (a plain folder works too)</li>
</ul>

<h2>2. Install Python</h2>
<ol>
<li>Open <code>python.org/downloads</code> and download Python 3.14.</li>
<li>On the first screen of the installer, tick <b>Add python.exe to PATH</b>.</li>
<li>Check it in a new PowerShell window: <code>python --version</code> → <code>Python 3.14…</code></li>
</ol>

<h2>3. Download Prompt Buddy from GitHub</h2>
<p><b>A) As a ZIP (no git needed):</b> on the GitHub page click the green <b>Code</b> button →
<b>Download ZIP</b>, then unzip it, for example to <code>Documents\\prompt-buddy</code>.</p>
<p><b>B) With git:</b></p>
<pre>git clone {REPO_URL}.git
cd prompt-buddy</pre>

<h2>4. Install the dependencies</h2>
<p>Open PowerShell in the project folder (right-click inside the folder → <i>Open in Terminal</i>)
and run these one after the other:</p>
<pre>python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt</pre>
<p class="note">If <code>Activate.ps1</code> gives an error, run this once first:
<code>Set-ExecutionPolicy -Scope CurrentUser RemoteSigned</code></p>

<h2>5. Start</h2>
<pre>python app.py</pre>
<p>Without a console window: <code>pythonw app.py</code>. The Prompt Buddy icon appears in the system
tray (next to the clock). For a desktop shortcut use the target
<code>"&lt;folder&gt;\\.venv\\Scripts\\pythonw.exe" "&lt;folder&gt;\\app.py"</code> and
<code>prompt_buddy.ico</code> as the icon. Only one copy runs at a time.</p>

<h2>6. First setup</h2>
<ol>
<li>Right-click the tray icon → <b>Settings</b>.</li>
<li>On the <b>AI provider</b> page choose <b>Claude (Anthropic)</b> or <b>OpenAI or compatible</b> and enter its
<b>API key</b>. It goes into Windows Credential Manager, not into a file. <b>Test connection</b>
checks it with one tiny call.</li>
<li>Choose your <b>Obsidian vault folder</b>. Prompt Buddy creates its own folder in it
(<code>Prompt Buddy</code> with an English interface, <code>50 Prompt Buddy</code> with a Hungarian
one) and never overwrites an existing file.</li>
<li>Pick the language and theme, and on the <b>Ghost</b> page the ghost's colour, size and motion.
Then click <b>Save</b>.</li>
</ol>

<h2>7. Usage</h2>
<ol>
<li>Open the Claude desktop app, Claude Code in VS Code, claude.ai, the ChatGPT desktop app or
chatgpt.com.</li>
<li>A small <b>ghost</b> sits on the top edge of the input box, at its top-left corner. Click it to
open the panel; click it again to close it.</li>
<li>Type your prompt. After a short pause you get the score, questions, blue suggestions and grey
ghost text. The ghost turns <b>red</b> for a weak prompt (below 40) and <b>green</b> for a strong one
(70 and up).</li>
<li><b>Ctrl+Enter</b> sends the prompt, <b>Esc</b> only pastes it into the app's input box.</li>
</ol>
<table cellspacing="0">
<tr><th>Key</th><th>What it does</th></tr>
<tr><td><b>Tab</b></td><td>ghost text: next word; otherwise accept the blue suggestion</td></tr>
<tr><td><b>Tab, Tab</b></td><td>accept the whole ghost text</td></tr>
<tr><td><b>Shift+Tab</b></td><td>reject the blue suggestion</td></tr>
<tr><td><b>Ctrl+Space</b></td><td>insert the suggested skill / command</td></tr>
<tr><td><b>Ctrl+Shift+Space</b></td><td>dismiss the skill suggestion</td></tr>
<tr><td><b>Alt+1…3</b></td><td>empty input box: accept a next-prompt suggestion</td></tr>
<tr><td><b>F5</b></td><td>re-analyze now</td></tr>
<tr><td><b>Ctrl+Z</b></td><td>undo</td></tr>
</table>

<h2>8. If something doesn't work</h2>
<ul>
<li><b>"No module named …":</b> the virtual environment is not activated, or
<code>pip install -r requirements.txt</code> was skipped.</li>
<li><b>The ghost doesn't appear:</b> click into the app's input box. Prompt Buddy watches the Claude
desktop app, Claude Code in VS Code, the ChatGPT desktop app, and claude.ai and chatgpt.com in a
browser.</li>
<li><b>Prompt Buddy doesn't start:</b> delete <code>%APPDATA%\\PromptBuddy\\config.json</code>
(settings go back to defaults, your API keys are kept) and start again. For detailed output:
<code>python app.py --debug</code>.</li>
<li><b>No API key:</b> on the <b>AI provider</b> page of Settings choose <b>Offline</b> mode.</li>
</ul>
<p>Full description of every feature and setting: <code>README.md</code> in the project folder
(Hungarian: <code>README.hu.md</code>), or {REPO_URL}</p>
""",
}

HU = {
    "file": "Telepitesi-utmutato.pdf",
    "title": "Prompt Buddy – Telepítési útmutató",
    "html": f"""
<h1>Prompt Buddy</h1>
<p class="sub">Gyors telepítési és használati útmutató · Windows 10/11</p>
<p>A Prompt Buddy a <b>Claude</b> vagy a <b>ChatGPT</b> beviteli mezője fölé illeszkedő prompt-segéd:
pontozza a promptot, tisztázó kérdéseket tesz fel, javít, befejezi a mondatot, és a Claude Code-ban
ajánlja a telepített skilleket. A Claude és a ChatGPT alkalmazásokat nem módosítja. Rendszergazdai
jog nem kell.</p>

<h2>1. Amire szükséged lesz</h2>
<ul>
<li><b>Windows 10 vagy 11</b></li>
<li><b>Python 3.14</b> (a következő lépésben telepíted)</li>
<li><b>API-kulcs</b> az AI-funkciókhoz, ezek egyike: <b>Anthropic</b> (<code>console.anthropic.com</code>),
<b>OpenAI</b> (<code>platform.openai.com</code>) vagy bármely <b>OpenAI-kompatibilis</b> végpont
(egy helyi Ollamához nem kell kulcs). Kulcs nélkül csak az offline mód működik. Az API-használatot a
szolgáltató számlázza; a ChatGPT Plus előfizetés ezt nem tartalmazza.</li>
<li>Ajánlott: egy <b>Obsidian-vault</b> mappa (egy sima mappa is jó)</li>
</ul>

<h2>2. Python telepítése</h2>
<ol>
<li>Nyisd meg a <code>python.org/downloads</code> oldalt, és töltsd le a Python 3.14-et.</li>
<li>A telepítő első ablakában pipáld be: <b>Add python.exe to PATH</b>.</li>
<li>Ellenőrzés egy új PowerShell-ablakban: <code>python --version</code> → <code>Python 3.14…</code></li>
</ol>

<h2>3. A Prompt Buddy letöltése a GitHubról</h2>
<p><b>A) ZIP-ként (git nélkül):</b> a GitHub-oldalon kattints a zöld <b>Code</b> gombra →
<b>Download ZIP</b>, majd csomagold ki például ide: <code>Dokumentumok\\prompt-buddy</code>.</p>
<p><b>B) git-tel:</b></p>
<pre>git clone {REPO_URL}.git
cd prompt-buddy</pre>

<h2>4. Függőségek telepítése</h2>
<p>Nyiss PowerShellt a projektmappában (a mappában jobb klikk → <i>Megnyitás terminálban</i>), és
futtasd egymás után:</p>
<pre>python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt</pre>
<p class="note">Ha az <code>Activate.ps1</code> hibát ad, előtte futtasd egyszer:
<code>Set-ExecutionPolicy -Scope CurrentUser RemoteSigned</code></p>

<h2>5. Indítás</h2>
<pre>python app.py</pre>
<p>Konzolablak nélkül: <code>pythonw app.py</code>. A tálcán (az óra mellett) megjelenik a Prompt
Buddy ikonja. Asztali parancsikonhoz a cél:
<code>"&lt;mappa&gt;\\.venv\\Scripts\\pythonw.exe" "&lt;mappa&gt;\\app.py"</code>, ikonnak a
<code>prompt_buddy.ico</code> állítható be. A program egyszerre csak egy példányban fut.</p>

<h2>6. Első beállítás</h2>
<ol>
<li>Jobb klikk a tálcaikonon → <b>Beállítások</b>.</li>
<li>Az <b>AI szolgáltató</b> lapon válaszd a <b>Claude (Anthropic)</b> vagy az <b>OpenAI vagy kompatibilis</b>
lehetőséget, és add meg az <b>API-kulcsát</b>. A Windows Hitelesítőadat-kezelőjébe kerül, nem
fájlba. A <b>Kapcsolat tesztelése</b> gomb egy apró hívással ellenőrzi.</li>
<li>Add meg az <b>Obsidian vault mappát</b>. A program ebben létrehozza a saját mappáját (magyar
felületnél <code>50 Prompt Buddy</code>, angolnál <code>Prompt Buddy</code>); meglévő fájlt nem ír
felül.</li>
<li>Válaszd ki a nyelvet és a témát, a <b>Szellem</b> lapon pedig a szellem színét, méretét és
mozgását, majd <b>Mentés</b>.</li>
</ol>

<h2>7. Használat</h2>
<ol>
<li>Nyisd meg a Claude asztali appot, a Claude Code-ot a VS Code-ban, a claude.ai-t, a ChatGPT
asztali appot vagy a chatgpt.com-ot.</li>
<li>A beviteli mező tetején, a bal felső sarokban ül a kis <b>szellem</b>. Kattints rá: megnyílik a
panel; újabb kattintásra bezárul.</li>
<li>Írd be a promptot. Rövid szünet után jön a pontszám, a kérdések, a kék javaslatok és a szürke
szellemszöveg. Gyenge promptnál (40 alatt) a szellem <b>piros</b> lesz, erősnél (70-től) <b>zöld</b>.</li>
<li><b>Ctrl+Enter</b> elküldi a promptot, <b>Esc</b> csak beilleszti az alkalmazás mezőjébe.</li>
</ol>
<table cellspacing="0">
<tr><th>Billentyű</th><th>Mit csinál</th></tr>
<tr><td><b>Tab</b></td><td>szellemszöveg: következő szó; különben a kék javaslat elfogadása</td></tr>
<tr><td><b>Tab, Tab</b></td><td>a teljes szellemszöveg elfogadása</td></tr>
<tr><td><b>Shift+Tab</b></td><td>a kék javaslat elvetése</td></tr>
<tr><td><b>Ctrl+Space</b></td><td>a javasolt skill / parancs beillesztése</td></tr>
<tr><td><b>Ctrl+Shift+Space</b></td><td>a skill-ajánlás elvetése</td></tr>
<tr><td><b>Alt+1…3</b></td><td>üres mezőben: egy következő-prompt javaslat elfogadása</td></tr>
<tr><td><b>F5</b></td><td>újraelemzés most</td></tr>
<tr><td><b>Ctrl+Z</b></td><td>visszavonás</td></tr>
</table>

<h2>8. Ha valami nem működik</h2>
<ul>
<li><b>„No module named …”:</b> a virtuális környezet nincs aktiválva, vagy kimaradt a
<code>pip install -r requirements.txt</code>.</li>
<li><b>Nem jelenik meg a szellem:</b> kattints az alkalmazás beviteli mezőjébe. A program a Claude
asztali appot, a Claude Code-ot a VS Code-ban, a ChatGPT asztali appot, valamint a böngészőben
nyitott claude.ai-t és chatgpt.com-ot figyeli.</li>
<li><b>Nem indul el a program:</b> töröld a <code>%APPDATA%\\PromptBuddy\\config.json</code> fájlt
(a beállítások alapértékre állnak, az API-kulcsok megmaradnak), és indítsd újra. Részletes
kimenethez: <code>python app.py --debug</code>.</li>
<li><b>Nincs API-kulcsod:</b> a Beállítások <b>AI szolgáltató</b> lapján válaszd az <b>Offline</b>
módot.</li>
</ul>
<p>Részletes leírás minden funkcióról és beállításról: <code>README.hu.md</code> a projekt mappájában
(angolul: <code>README.md</code>), vagy {REPO_URL}</p>
""",
}


def build(spec: dict, out_dir: Path = DOCS) -> Path:
    """Writes one guide as an A4 PDF; QTextDocument.print() adds the page numbers."""
    out = out_dir / spec["file"]
    writer = QPdfWriter(str(out))
    writer.setTitle(spec["title"])
    writer.setCreator("Prompt Buddy")
    writer.setResolution(300)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                     QMarginsF(18, 16, 18, 16), QPageLayout.Unit.Millimeter))
    doc = QTextDocument()
    doc.setDefaultFont(QFont("Segoe UI", 9))
    doc.setDefaultStyleSheet(CSS)
    doc.setHtml(spec["html"])
    doc.print_(writer)
    return out


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)  # noqa: F841 – fonts need it
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else DOCS
    for spec in (EN, HU):
        print(build(spec, out_dir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
