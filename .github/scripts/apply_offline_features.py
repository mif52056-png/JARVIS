from pathlib import Path
import json
import re

ROOT = Path.cwd()
main_path = ROOT / "main.js"
package_path = ROOT / "package.json"
main = main_path.read_text(encoding="utf-8")

pattern = re.compile(
    r"const builtIn = await handleBuiltInCommand\\(text\\);\\s*"
    r"const answer = builtIn\\.handled \\? builtIn\\.text : await askModel\\(\\);"
)
replacement = """const builtIn = await handleBuiltInCommand(text);
    let answer;
    if (builtIn.handled) {
      answer = builtIn.text;
    } else if (!getApiKey()) {
      // Local actions and browser search stay available when the user has no AI API key.
      const query = text.replace(/^(?:эй\\\\s+)?(?:джарвис|жарвис|джарвес|jarvis)[,\\\\s]+/i, '').trim();
      const searchText = query || text;
      await openUrl('https://www.google.com/search?q=' + encodeURIComponent(searchText));
      recordActivity('Интернет-поиск без API: ' + searchText, 'success');
      answer = 'Открыл результаты поиска в браузере: ' + searchText +
        '. Для свободного диалога с нейросетью подключите API-ключ. Локальные команды и поиск работают без него.';
    } else {
      answer = await askModel();
    }"""
main, count = pattern.subn(replacement, main, count=1)
if count != 1:
    raise SystemExit(
        "Не удалось найти ожидаемый участок маршрутизации built-in commands / askModel. "
        "Сборка остановлена, чтобы не менять неизвестный участок исходного кода."
    )

package = json.loads(package_path.read_text(encoding="utf-8"))
package["version"] = "1.4.0"
main_path.write_text(main, encoding="utf-8")
package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

assert "Интернет-поиск без API" in main
assert "if (!getApiKey())" in main
assert package["version"] == "1.4.0"
print("Applied JARVIS 1.4.0 no-API internet-search fallback.")
