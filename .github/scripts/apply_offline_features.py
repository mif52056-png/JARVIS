from pathlib import Path
import json
import re
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except (AttributeError, OSError):
    pass

ROOT = Path.cwd()
main_path = ROOT / "main.js"
package_path = ROOT / "package.json"
main = main_path.read_text(encoding="utf-8")

old = """    const builtIn = await handleBuiltInCommand(text);
    const answer = builtIn.handled ? builtIn.text : await askModel();"""
new = """    const builtIn = await handleBuiltInCommand(text);
    let answer;
    if (builtIn.handled) {
      answer = builtIn.text;
    } else if (!getApiKey()) {
      // When there is no AI key, open a browser search instead of returning an API error.
      const query = text.replace(/^(?:эй\\s+)?(?:джарвис|жарвис|джарвес|jarvis)[,\\s]+/i, '').trim();
      const searchText = query || text;
      await openUrl('https://www.google.com/search?q=' + encodeURIComponent(searchText));
      recordActivity('Интернет-поиск без API: ' + searchText, 'success');
      answer = 'Открыл результаты поиска в браузере: ' + searchText +
        '. Для свободного диалога с нейросетью подключите API-ключ. Локальные команды и поиск работают без него.';
    } else {
      answer = await askModel();
    }"""
if old not in main:
    raise SystemExit("Не найден точный участок askModel в main.js; сборка остановлена.")
main = main.replace(old, new, 1)

package = json.loads(package_path.read_text(encoding="utf-8"))
package["version"] = "1.5.2"
main_path.write_text(main, encoding="utf-8")
package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

assert "Интернет-поиск без API" in main
assert "if (!getApiKey())" in main
assert package["version"] == "1.5.2"
print("Applied JARVIS 1.5.2 no-API internet-search fallback.")
