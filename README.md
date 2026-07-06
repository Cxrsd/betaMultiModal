# Songscribe

Локальный базовый конвейер для получения черновика текста песни:

1. декодирует MP3/FLAC/M4A и другие форматы в WAV;
2. отделяет вокал с помощью Demucs;
3. находит участки, где в вокальном stem действительно есть сигнал;
4. распознаёт их через `faster-whisper`;
5. сохраняет обычный текст, SRT, JSON с уверенностью и отдельный список
   сомнительных строк.

Это инструмент для ускорения ручной расшифровки, а не источник достоверного
текста. Пение, бэк-вокал, реверберация и намеренно смазанная дикция всё ещё
дают ошибки и правдоподобные галлюцинации.

## Установка

Нужен Python 3.10-3.12. В этой папке команда `python` указывает на Python 3.11,
он подходит.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[separation,dev]"
```

При первом запуске Demucs и Whisper загрузят веса моделей. Для CUDA должны
быть установлены совместимые NVIDIA-драйвер и сборка PyTorch. Если CUDA
недоступна, программа сразу использует CPU.

Проверить, видит ли установленный PyTorch видеокарту:

```powershell
python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

Если вывод содержит `+cpu` или `False`, распознавание работает, но отделение
вокала будет медленнее.

## Запуск

```powershell
songscribe "C:\Music\track.mp3" --language ru --prompt "Исполнитель, название"
```

Результаты появятся в `output`:

- `lyrics.txt` — черновой текст;
- `lyrics.srt` — строки с таймкодами;
- `review.txt` — строки с низкой уверенностью;
- `transcript.json` — данные для будущего редактора или ансамбля моделей.

Полезные варианты:

```powershell
# Английская песня, другой каталог результата
songscribe song.flac --language en -o output\song

# Уже есть хороший isolated vocals
songscribe song.mp3 --vocals vocals.wav --language en

# Не резать вокал на активные участки
songscribe song.mp3 --whole-file

# Быстрее, но несколько хуже разделение
songscribe song.mp3 --separator-model htdemucs

# Полностью на CPU
songscribe song.mp3 --device cpu --compute-type int8
```

На RTX 3060 Ti разумная стартовая конфигурация — `htdemucs_ft`,
`large-v3`, `cuda`, `float16`.

## Почему не «срезать пики»

Амплитудные пики не соответствуют отдельно мелодии или вокалу. Ударные,
согласные и атаки вокала занимают пересекающиеся области времени и частот.
Клиппинг, гейт или грубое спектральное вычитание часто уничтожают именно
фонемные признаки, нужные распознавателю.

Практически полезнее:

1. получить несколько vocal stems разными разделителями;
2. распознать исходный микс и каждый stem;
3. сравнить гипотезы по таймкодам;
4. пометить расхождения для ручной проверки.

Следующий качественный шаг для проекта — добавить Mel/BS-RoFormer как второй
backend и собрать консенсус нескольких транскрипций.

## Запись звука из браузера

На Windows можно записать системный аудиовыход без расширений браузера:

```powershell
pip install -e ".[capture]"
songscribe-capture "track.flac"
```

После запуска команды включите песню. Когда она закончится, нажмите `Ctrl+C`.
Записанное аудио не потеряется: команда удалит тишину до и после трека и
сохранит стерео FLAC 48 кГц.

Для автоматической остановки:

```powershell
songscribe-capture "track.flac" --seconds 300
```

Посмотреть аудиовыходы или выбрать конкретный:

```powershell
songscribe-capture --list-devices
songscribe-capture "track.flac" --speaker "Yeti"
```

Команда записывает именно системный выход, поэтому уведомления и другие звуки
Windows тоже попадут в файл. Перед записью лучше закрыть приложения, которые
могут издавать звук.

## Media Combiner

`songscribe` теперь можно использовать как вторичный модуль внутри более общего
локального комбайна:

```powershell
media-combiner --help
```

Первый слой отвечает за получение медиа:

```powershell
# Найти картинки, аудио и видео в сохранённом HTML или странице
media-combiner scan-html page.html --base-url "https://example.com/post"

# То же, но JSON для дальнейшей обработки
media-combiner scan-html page.html --json -o work\candidates.json

# Скачать CDN-ссылку в raw\ и записать manifest.json
media-combiner download "https://cdn.example.com/image.webp" -o raw

# Записать системный аудиовыход, если CDN-ссылки нет или поток защищён
media-combiner capture-audio "track.flac" --seconds 300
```

Второй слой обрабатывает уже полученный файл:

```powershell
media-combiner scribe "track.flac" --language en
```

`scan-html` достаёт ссылки из `src`, `srcset`, `poster`, `og:image`,
`og:video`, `og:audio`, CSS `url(...)` и JSON/JS-литералов вида
`https:\/\/cdn...`.

## Browser Extension

Для удобного режима без ручных `curl` есть минимальное Chrome/Edge-расширение:

```text
extension\media-combiner
```

Установка:

1. откройте `chrome://extensions` или `edge://extensions`;
2. включите Developer mode;
3. нажмите `Load unpacked`;
4. выберите папку `extension\media-combiner`.

Что умеет:

- ПКМ по картинке, видео, аудио или ссылке → `Media Combiner: download ...`;
- иконка расширения → `Pick element` → ЛКМ по элементу на странице;
- иконка расширения → `Scan page` для поиска медиа по всей странице;
- иконка расширения → `Record 8s probe`, чтобы скачать короткий аудио-пробник
  текущей вкладки;
- иконка расширения → `Start tab audio recording`, затем `Stop & download
  recording`, чтобы записать полный звук вкладки;
- в найденных URL есть кнопки `Download`, `Copy URL`, `Copy CLI`.

`Download` сохраняет через браузер в папку загрузок. `Copy CLI` копирует команду
вида:

```powershell
media-combiner download "https://cdn.example.com/file.webp" -o raw
```

Для аудио UX внутри расширения есть два режима.

**Local FLAC bridge** — lossless-захват через Python и системный loopback:

```powershell
media-combiner-bridge
```

Или из корня проекта удобным launcher-скриптом:

```powershell
.\start-media-bridge.ps1
```

После запуска bridge в popup доступны:

- `Probe FLAC` — записать 8 секунд в `captures\probe-....flac`;
- `Start FLAC` — начать запись;
- `Stop FLAC` — остановить и сохранить `captures\capture-....flac`;
- `Status` — проверить, жив ли bridge и идёт ли запись.

Этот режим зависит от того, что реально уходит в аудиовыход Windows. Громкость
плеера, громкость вкладки/браузера и системный микшер влияют на уровень записи.
Если звук замьючен, bridge запишет тишину.

**Tab WebM recorder** — запись активной вкладки через Chrome `tabCapture`:

1. откройте вкладку, где играет нужный звук;
2. нажмите `Probe WebM`;
3. послушайте скачанный `.webm`;
4. если это то, нажмите `Start WebM`;
5. после конца трека нажмите `Stop WebM`.

Расширение пишет звук активной вкладки, поэтому уведомления Windows и звук
других приложений в файл не попадают. Формат браузерной записи — WebM/Opus; его
можно передать в `songscribe` или конвертировать через FFmpeg.

То есть расширение — удобная кнопка и селектор, а локальный CLI остаётся ядром,
которое пишет `manifest.json`, умеет audio capture и запускает `scribe`.
