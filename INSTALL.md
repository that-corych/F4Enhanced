# Установка / Installation

## Русский

1. Закрой Fallout 4. Если рядом с `Fallout4.exe` уже есть `dxgi.dll` или `d3d11.dll` от ENB, ReShade или другого мода, **не заменяй файл вслепую**. Сделай резервную копию текущей установки. Для первого теста используй один графический инжектор.
2. Скачай [обычную версию ReShade](https://reshade.me/). В установщике выбери именно `Fallout4.exe` и API **DirectX 10/11/12**. На шаге выбора пакетов включи **Standard Effects**: оттуда устанавливается `ReShade.fxh`. Если рабочий ReShade и заголовок уже есть, переустанавливать его не нужно.
3. Из релизного ZIP скопируй `Fallout4ScreenReflections.ini` в папку с `Fallout4.exe`, а папку `reshade-shaders` объедини с одноимённой папкой внутри игры. Сохрани существующие файлы других модов.
4. Открой игру. Нажми **Home**, выбери пресет `Fallout4ScreenReflections.ini` и убедись, что эффект загрузился без ошибок компиляции.
5. Если отражений нет или картинка «плывёт», открой **Add-ons → Generic Depth** и проверь буфер глубины. При необходимости установи стандартный эффект **DisplayDepth** через установщик ReShade и проверь, что близкие и далёкие объекты хорошо различаются. Не угадывай reversed/logarithmic depth: сначала проверь картинку с диагностикой.
6. В параметрах эффекта **Diagnostic view → Linear depth** показывает линейную глубину, **Reflection coverage** показывает, где лучи нашли поверхность. После проверки верни **Composite**. При неверной перспективе подстрой **Vertical camera FOV** под камеру мира. Для большей скорости начни с 16–24 шагов вместо 32.
7. В пресете **Contact Ambient Occlusion** включён: начни с силы 0.27 и радиуса 17 px, затем сравни стыки стен и пола. **Wasteland Color (SDR)** выключен: это отдельный эффект, если захочешь чуть контрастнее картинку. Не включай его в HDR; он также меняет цвет интерфейса.
8. Для первого сравнения: одно место, одинаковая погода и камера, эффект выключен/включён. Попробуй мокрую дорогу и интерьер с водой. Для замера FPS не меняй пресет между замерами и не включай несколько SSR-эффектов одновременно.

**Откат:** отключи эффект или выбери предыдущий пресет. Для удаления убери файлы этого мода; чужие шейдеры и инжектор ReShade не удаляй. Мод не меняет настройки графики Fallout 4 и не трогает сохранения.

**F4Multiplayer:** совместимость не проверена. Сначала тестируй в одиночной игре. Если при игре по сети ReShade перестаёт отдавать глубину, не отключай защитные ограничения ради эффекта.

## English

Install standard [ReShade](https://reshade.me/) for `Fallout4.exe` (DirectX 10/11/12) with **Standard Effects** for ReShade.fxh. Merge the archive's `reshade-shaders` into the game directory and copy the preset beside the executable. Open **Home** in-game and select the preset. Use **DisplayDepth** and the **Generic Depth** add-on when diagnosing invalid depth. Do not overwrite another renderer's proxy DLL. Uninstall by removing this package's files or deselecting its effect; this package changes no saves.
