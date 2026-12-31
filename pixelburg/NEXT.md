# Что дальше

## Сейчас
- 1.4.0 (code 6) загружена в Google Play (на проверке). Следующая — 1.5.0, только новый визуал.
- План обновлений по пунктам — ROADMAP.md (один пункт на чат). Сделаны пункты 1–28, 30–33, 29, 42–50 и отдельная задача «30 новых объектов» (вне ROADMAP).

## Визуал 1.5.0 (ветка claude/visual-1.5, ROADMAP 51–56)
- Графику рисует пользователь в Gemini по моим промптам (английский, к каждому прикладывается фото docs/style_ref.webp). Рисовать мир кодом пользователь отверг.
- Исходные листы — art_src/ (есть .gdignore, в игру не попадает); docs/ тоже с .gdignore.
- Сделано 51: все 80 иконок (листы 1–5 по icon_sheet_names.json). Gemini любит класть иконки на квадратные плашки и белый фон — помогает
  отдельный промпт «sticker sheet» + второй картинкой прикладывать удачный лист. Свечение (street, exit) смешивается с маджентой — розовый ореол перекрашен в тёплый.
- Data.NEWS_VERSION = "1.5.0", NEWS переписан под визуал; версия в project.godot/export_presets ещё 1.4.0 (поднять при сборке, code 7).
- Сделано 52: UI-кит Gemini (art_src/ui: buttons, kit, ranks) → tools/art/cut_kit.py (сетка, имена, size, square).
  Кнопки — assets/ui/round_<цвет>[_p].png (navy, green, orange, red, blue, purple, grey, gold; квадратные, имена старые).
  Панели — assets/ui/kit/*.png, рисуются scripts/kit_box.gd (KitBox: 9-slice, размер угла на экране dst не зависит от src в картинке;
  src_b/dst_b — высокий низ, keep_mid — остриё щита не растягивается). hud._sb/_btn_sb теперь KitBox; INK светлый, _ink() осветляет тёмные цвета текста.
  Раскладка HUD: _build_top (щит со значком звания ui/ranks/rank_<Game.rank> + время; ресурсы в рамке справа + шестерёнка),
  _place_time (на узком экране время уходит под ресурсы), _build_side (side_col слева: письма, задания, финансы, законы, награды, праздник;
  глаз и камера справа внизу), _build_bottom (док: земля, лапа, бульдозер, дорога + большая золотая кнопка магазина). Значки: _set_badge.
  ui_test снимает u0_hud (UI_HUD_ONLY=1 — только он); проверено на 1280x720, 1600x720, 1024x768. logic_test: кит и гербы на месте.
- Сделано 53: 7 текстур земли Gemini (art_src/ground/*.jpg → assets/ground/*.png 512 px; grass/dirt/asphalt подогнаны по среднему цвету,
  остальные как есть; швы у Gemini уже бесшовные). ground.gd грузит слои 512 (было 256). tools/dev/shot.gd закрывает окно награды перед снимками.
- Сделано 54: природа Gemini (art_src/nature/trees.jpg, under.jpg) → cut_kit size=0 → tools/art/nature_gemini.py CUT:
  tree_0..15, under_0..15 (0-3 кусты, 4-7 цветы, 8-9 трава, 10-11 камни, 12 пень, 13 бревно, 14 грибы, 15 камыш), clump_0..19 собраны
  из новых деревьев (14..19 — хвойные). Текстуры 2x, meta "s": 0.5 (scenery._tree_sprite ставит scale). Тени рисует скрипт (вправо, как солнце).
  despill убирает маджентовый ореол (у сакуры и розовых цветов только по краю). Scenery: FOREST_UNDER, MEADOW_UNDER (на лугах 1–2 на каждой 3-й клетке), REEDS у воды.
  shot.gd снимает g4b_woods (ближайший лес).
- 55 (дома, 1.5.1) идёт: tools/art/buildings_gemini.py SHEET 3x3 id1,id2,id3 night=NIGHT_SHEET (строка = дом, столбцы = уровни 1–3).
  Пишет assets/buildings/g_<id>_<lvl>.png (+_sh, _shf, _glow), meta всех 4 поворотов: tex, flip (повороты 1 и 3 — зеркало), s, o, w,
  sh2/glow2 {tex,o,w,flip}, points door_a/b/t (дверь ищется по картинке), door_g/entry_g как были. Старые спрайты id удаляются.
  Код: Assets.btex/place_body/place_layer, building_view (_sc), city ghost, hud card, scenery village. Ночь: Gemini перерисовывает лист ночью
  (тот же лист), окна = тёплые яркие пиксели ночной картинки; сдвиг подбирается сам. load_sheet обрезает рамку скриншота.
  Готово 12 домов: house_small, house_american, house_tajik, house_log, house_adobe, house_brick, house_aframe, house_container, house_med,
  house_duplex, house_asian, cottage (art_src/buildings/homes_1..4[_night].jpg; картинки Gemini 1024 px → текстуры 1x, не 2x).
  Все промпты: docs/GEMINI_PROMPTS.md (генератор tools/art/gemini_prompts.py, план листов tools/art/gemini_sheets.json:
  message/image/grid/ids). Листы зданий 3x4 (4 здания × 3 уровня), высокие 3x2, украшения/фонари/стройки и машины 4x4 без уровней и без ночи
  (для них нарезку ещё надо написать). Картинки сообщения N: art_src/buildings/mN_<image>.jpg и mN_<image>_night.jpg.
  Готово ВСЕ здания из сообщений 1–21 (кроме повторов брендов 11.2–12): 185 зданий + 21 украшение/стройка.
  Украшения: buildings_gemini.py SHEET 4x4 id,...,- single=1 (одна картинка на 3 уровня; высокие тонкие — по высоте старого спрайта,
  OLD_META=путь к старому meta.json из git). Сообщение 21.2 ячейки 6–16 (остановка-юнит, фонари, светофор, табличка, леса строек,
  плакаты) и 22 (машины, art_src/buildings/m22_*.jpg) ещё НЕ подключены: у них свой код (units/, scaffold_N, car_ атласы).
- Качество (без Gemini): tools/art/fix_glass.py (лиловое стекло → голубое, только по списку стеклянных зданий; бренд nitka фиолетовый — не трогать),
  tools/art/upscale_buildings.py LapSRN_x2.pb (нейро-увеличение x2 всех g_*, meta s/2, o/w ×2, "up": 2 — повторно не трогает;
  opencv-contrib-python-headless 4.10, модель с raw.githubusercontent.com/fannymonori/TF-LapSRN/master/export/LapSRN_x2.pb).
  Новые здания в импорте ~93 МБ. Фонари/светофор/табличка: tools/art/props_gemini.py (units/meta props: "s", o в пикселях текстуры).
  Леса строек: tools/art/scaffold_gemini.py (g_scaffold_N, высота как у старых ×1.25). Не сделано: плакаты (атлас кадров), машины (16 направлений + перекраска, Gemini дал 2 вида).
- Чёткие здания (HD): tools/art/hd_sheets.sh (Real-ESRGAN realesrgan-x4plus-anime в /opt/realesrgan, CPU через lavapipe:
  VK_ICD_FILENAMES=/opt/lavapipe/lvp_icd.json; ~6 мин на лист) → art_src/hd/*.png (2x исходника). Затем
  OLD_META=старый_meta.json SR_MODEL=/opt/sr/LapSRN_x2.pb python3 tools/art/recut_hd.py — режет все здания заново
  (большим зданиям ещё LapSRN x2), леса строек, стекло. upscale_buildings.py после него НЕ запускать.
  Потом python3 tools/art/shrink_layers.py: тени ×1/4, свет окон ×1/2 (meta "k", Assets.place_layer). Ассеты ~163 МБ.
  Минус: модель anime сглаживает мелкую фактуру (кирпич).
