# RUDE Karaoke

Domowe karaoke na Windows. Dodaj nagranie i tekst, a aplikacja przygotuje podkład, dopasuje słowa do muzyki i wyznaczy linię melodyczną. Podczas śpiewania porównuje dźwięk z mikrofonu z melodią wokalu. Po występie pokazuje ranking.

![RUDE Karaoke — odtwarzacz i biblioteka](Podglad-RUDE.png)

Aplikacja działa w przeglądarce pod adresem [127.0.0.1:8765](http://127.0.0.1:8765/). Po instalacji można przygotowywać lokalne pliki i śpiewać bez internetu. Pierwsze uruchomienie zaczyna się od pustej biblioteki. Utwory widoczne na podglądzie są przykładowe.

## Co potrafi

- **Ruletka** — losuje piosenkę z zaznaczonych utworów. Po finale z fajerwerkami możesz otworzyć utwór w odtwarzaczu, zacząć śpiewanie lub włączyć tryb TV.
- **Import wielu plików** — przeciągnij nagrania, sprawdź teksty i uruchom kolejkę. Możesz ponowić nieudane pozycje.
- **Automatyczne wyszukiwanie tekstów** — aplikacja szuka w [LRCLIB](https://lrclib.net/docs) według wykonawcy i tytułu. Działa dla plików lokalnych, filmów i playlist YouTube. Możesz wyłączyć wyszukiwanie przed dodaniem nagrań. Przeglądarka zapamiętuje ten wybór.
- **Linki i playlisty YouTube** — wczytaj tytuły z jednej lub kilku playlist, usuń niepotrzebne pozycje i dopisz tekst do każdego filmu. Możesz też łączyć linki z plikami w jednej kolejce.
- **Miks na żywo** — suwak Wokal płynnie miesza podkład (0%) z oryginalnym nagraniem (100%). Drugi suwak steruje głośnością całości. Przeglądarka zapamiętuje oba ustawienia.
- **Memiczne okładki** — Qwen czyta tekst piosenki i wymyśla żart sytuacyjny. Realistic Vision generuje fotograficzną okładkę 512 × 512. Paleta sceny pochodzi z gotowego zdjęcia. W ustawieniach wybierz **Wygeneruj memiczną okładkę**, żeby odświeżyć ilustrację dowolnej piosenki bez ponownej analizy nagrania.
- **Scena reagująca na muzykę** — światła po bokach sceny pulsują w kolorach okładki. Reagują na bas i wyższe częstotliwości. Systemowa opcja ograniczenia ruchu wyłącza animację.
- **Synchronizacja tekstu** — Whisper rozpoznaje słowa. Dla polskiego i angielskiego drugi model sprawdza ich położenie. Przy słabym dopasowaniu aplikacja ponawia analizę krótszych fragmentów.
- **Biblioteka** — wyszukiwanie również bez polskich znaków, sortowanie, losowanie, zmiana tytułu i przewijanie na wykresie dźwięku.
- **Śpiewanie i tryb TV** — podświetlane słowa, wykres nut, punkty na żywo, animacje trafień i fajerwerki. Za trafienie w innej oktawie też dostajesz punkty.
- **Ranking** — aplikacja dzieli wynik przez liczbę możliwych punktów w danym utworze. Pokazuje najlepszy występ każdej osoby, a przy równym procencie wyżej stawia większą liczbę punktów. Imiona porównuje bez uwzględniania wielkości liter.

| Ranga | D | C | B | A | S | S+ |
| --- | --- | --- | --- | --- | --- | --- |
| Próg wyniku | 0% | 50% | 65% | 80% | 90% | 95% |

## Instalacja na Windows x64

Pobierz kod repozytorium i rozpakuj go do folderu, w którym możesz zapisywać pliki. Poniższe polecenia wykonaj w **PowerShellu w folderze z plikiem `Karaoke.cmd`**.

### 1. Przygotuj komputer

| Potrzebujesz | Do czego służy |
| --- | --- |
| [Python 3.11 x64](https://www.python.org/downloads/release/python-3119/) z programem uruchamiającym `py` i pip | Serwer i analiza nagrań. Na stronie wybierz **Windows installer (64-bit)**. |
| [FFmpeg dla Windows](https://ffmpeg.org/download.html#build-windows) | Dekodowanie plików i zapis MP3. Dodaj folder `bin` zawierający `ffmpeg.exe` do zmiennej `Path`, a potem otwórz nowy terminal. |
| Chrome lub Edge i mikrofon | Mikrofon jest potrzebny do punktowanego występu. Do odsłuchu wystarczą głośniki lub słuchawki. |
| [Node.js](https://nodejs.org/en/download) z gałęzi 24 LTS | Opcjonalnie do importu z YouTube. Sprawdź dostępność poleceniem `node -v`. |

Sprawdź, czy oba wymagane programy są dostępne.

```powershell
py -3.11 --version
ffmpeg -version
```

### 2. Zainstaluj biblioteki i pobierz modele

```powershell
py -3.11 -m venv runtime
.\runtime\Scripts\python.exe -m pip install --upgrade pip
.\runtime\Scripts\python.exe -m pip install -r requirements.txt
.\runtime\Scripts\python.exe .\download_models.py
```

Skrypt pobiera około **4,6 GB** z Hugging Face i GitHuba do folderu `models/` i sprawdza sumy SHA-256. W tym około 3,5 GB zajmują modele i narzędzia do memów. Po przerwaniu uruchom ostatnie polecenie ponownie. Gotowe pliki zostaną pominięte. Jeśli istniejący plik ma inną sumę, skrypt zatrzyma się i wskaże go, aby można było zachować kopię.

| Model | Zastosowanie | Pliki w `models/` |
| --- | --- | --- |
| [Kim Vocal 2](https://huggingface.co/seanghay/uvr_models/blob/main/Kim_Vocal_2.onnx) | Oddzielanie wokalu | `vocal.onnx` |
| [Faster Whisper Small](https://huggingface.co/Systran/faster-whisper-small) | Rozpoznawanie słów i czasu ich wystąpienia | `whisper/` |
| [Wav2Vec2 XLSR Polish](https://huggingface.co/XDcobra/wav2vec2-large-xlsr-53-polish-ONNX) | Dodatkowa weryfikacja po polsku | `polish.onnx`, `polish.json`, `polish.LICENSE` |
| [Wav2Vec2 Base 960h](https://huggingface.co/Xenova/wav2vec2-base-960h) | Dodatkowa weryfikacja po angielsku | `english.onnx`, `english.json` |
| [Qwen3.5 2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF) | Pomysł na mem, lokalnie na CPU | `art/qwen.gguf` |
| [Realistic Vision 5.1](https://huggingface.co/SG161222/Realistic_Vision_V5.1_noVAE) | Zdjęcie z opisu sceny | `art/realistic.safetensors` |
| [Wielojęzyczny MiniLM](https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2) | Motyw plakatu zastępczego | `covers/model.onnx`, `covers/tokenizer.json` |

Przy aktualizacji starszej instalacji uruchom ponownie `download_models.py`. Pobierze też [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13815) i [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp/releases/tag/master-1352-400a530) dla Windows x64. Renderer korzysta z Vulkan, więc potrzebuje aktualnego sterownika GPU. Oba modele pracują lokalnie po kolei, po analizie audio. Tekst pozostaje na komputerze.

Jeśli render się nie uda, import dokończy się z plakatem zastępczym. Przy ręcznym ponowieniu poprzednia okładka zostaje do czasu udanego zapisu. Zmiany promptu znajdziesz w `meme_cover.py`.

### 3. Opcjonalnie włącz przyspieszenie NVIDIA

Podstawowa instalacja działa na procesorze. Jeśli masz kartę NVIDIA, np. RTX 2060, aktualny sterownik obsługujący CUDA 12 i kilka GB wolnego miejsca, możesz doinstalować biblioteki GPU. Wykonaj polecenie raz, na świeżej instalacji z pustym lub nieistniejącym folderem `gpu/`.

```powershell
.\runtime\Scripts\python.exe -m pip install --no-deps --target gpu -r requirements-gpu.txt
```

Program szuka bibliotek w `gpu/` przed wersją CPU. Po rozpoczęciu przygotowywania utworu sprawdź w konsoli, czy na liście jest `CUDAExecutionProvider`. Weryfikacja Wav2Vec2 zawsze korzysta z CPU. Aby wrócić do wersji CPU, zamknij aplikację i zmień nazwę folderu `gpu` na `gpu.backup`.

### 4. Uruchom aplikację

Kliknij dwukrotnie **Karaoke.cmd** albo wpisz w PowerShellu `.\Karaoke.cmd`. Zostaw okno konsoli otwarte. Jeśli przeglądarka nie otworzy się automatycznie, wejdź na [http://127.0.0.1:8765/](http://127.0.0.1:8765/). Aby zatrzymać serwer, naciśnij **Ctrl+C** w konsoli.

## Pierwszy występ

1. Przy pustej bibliotece od razu zobaczysz formularz. Później otworzysz go przyciskiem **Dodaj utwór**.
2. Przeciągnij jeden lub więcej plików, np. MP3, WAV, FLAC, M4A lub OGG. Limit to około 150 MB na plik. Nazwa w formacie `Wykonawca - Tytuł.mp3` pozwoli wyświetlić wykonawcę osobno.
3. Sprawdź znalezione teksty lub wklej własne. Umieść każdy wers w osobnym wierszu, bez nagłówków typu `[Refren]`. Zapisz wszystkie powtórzenia. Możesz też wpisać osobne `2x` do `9x` przed powtarzanym blokiem i zakończyć go pustym wierszem.
4. Kliknij **Przygotuj karaoke** lub **Przygotuj wszystkie**. Pliki są analizowane kolejno. Pozostaw serwer włączony do końca pracy. Czas zależy od długości nagrania, sprzętu i liczby powtórnych analiz.
5. Wybierz utwór. Przycisk odtwarzania uruchamia odsłuch. W ustawieniach możesz przełączyć **Podkład** na **Oryginał**.
6. Wpisz imię, wybierz **Śpiewaj** albo **Tryb TV** i zezwól przeglądarce na dostęp do mikrofonu. W trybie TV **Spacja** zatrzymuje i wznawia występ, a **Esc** zamyka pełny ekran. Strzałkami **← →** zmienisz poziom wokalu, a **↓ ↑** głośność całości w krokach po 5%.
7. Po zakończeniu utworu zobaczysz wyniki. Wybierz **Kolejny występ**, aby przekazać mikrofon następnej osobie.

## Ruletka imprezowa

Wybierz **Ruletka** w górnym pasku. Domyślnie zaznaczone są wszystkie utwory. Odznacz te, które chcesz pominąć, lub użyj pola **Wszystkie**, żeby zmienić zaznaczenie całej listy. Gdy wyszukujesz utwory, zbiorcze zaznaczanie działa tylko na wynikach wyszukiwania. Licznik pokazuje pełną pulę. Kliknij **Zakręć kołem**.

Po losowaniu możesz otworzyć utwór w odtwarzaczu lub wpisać imię i wybrać **Śpiewaj** albo **Tryb TV**. **Losuj ponownie** korzysta z tej samej puli, a **Zmień pulę** wraca do listy. Utwory wracają do losowania po wyczerpaniu puli. Zaznaczenie i historia losowań pozostają w pamięci do odświeżenia strony. Głośnik w rogu wycisza efekty ruletki. Systemowe ograniczenie animacji pozwala pominąć obrót koła i fajerwerki.

## Wydajność importu

Qwen przygotowuje opis okładki na procesorze równolegle z analizą dźwięku. Generowanie zdjęcia rusza po analizie, żeby ograniczyć zużycie pamięci GPU. Przy imporcie serii utworów aplikacja ponownie wykorzystuje separator wokalu, Whisper oraz modele weryfikujące dla używanych języków. Między utworami przenosi wagi Whisper z GPU do RAM. Po zakończeniu kolejki zwalnia modele analizy dźwięku. Qwen i generator zdjęć uruchamiają się osobno dla każdej okładki.

## Jak działa wyszukiwanie tekstów

RUDE odczytuje wykonawcę i tytuł z tagów ID3 w MP3, nazwy pliku w formacie `Wykonawca - Tytuł` albo nazwy filmu i kanału. Do LRCLIB wysyła tylko zapytanie o wykonawcę i tytuł. Długość nagrania, gdy jest znana, służy do porównania wersji lokalnie. Podczas wyszukiwania program nie rozpoznaje słów z dźwięku. Analiza wokalu rozpoczyna się później i służy synchronizacji oraz punktacji.

Przy jednoznacznym wyniku tekst pojawia się na karcie. Kliknij lupę, żeby poprawić zapytanie i porównać wersje przed wstawieniem. Przy braku wyniku możesz przejść do wyszukiwarki Tekstowo lub poszukać na stronach LyricFind przez Google i wkleić tekst samodzielnie. Wklejonego tekstu automatyczne wyszukiwanie nie nadpisze. Bez internetu użyj własnego tekstu.

## Dodawanie z YouTube

1. Wybierz **YouTube** i wklej adresy filmów lub playlist, po jednym w wierszu. Kliknij **Wczytaj linki** lub **Wczytaj playlistę**. Gdy adres filmu zawiera też parametr `list`, możesz dodać sam film albo wybrać **Wczytaj całą playlistę**.
2. Najpierw aplikacja odczyta metadane. Powtórzone linki na liście pominie. Sprawdź tytuły i usuń niechciane pozycje przyciskiem **×**. Każda karta zawiera też link do filmu.
3. Sprawdź teksty, uzupełnij brakujące i kliknij **Przygotuj wszystkie**. Dopiero wtedy program zacznie pobierać nagrania i przygotowywać je po kolei. Błąd jednego filmu nie zatrzymuje pozostałych. Możesz ponowić nieudane pozycje.

Import wymaga internetu i dostępu do playlisty bez logowania. Korzystaj z własnych nagrań lub materiałów z domeny publicznej. Limit na film to 15 minut i 150 MB. Część ograniczeń YouTube można wykryć dopiero w trakcie przygotowywania utworu.

## Gdy coś nie działa

| Objaw | Co sprawdzić |
| --- | --- |
| Po przeniesieniu folderu Python nie startuje | Wirtualne środowisko może wskazywać starą ścieżkę. Zamknij serwer, zmień nazwę `runtime` na `runtime.backup` i powtórz krok 2. Zachowaj `songs/`, `models/` i bazę wyników. |
| Brakuje biblioteki DLL | Zainstaluj [Microsoft Visual C++ Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe). Jeśli problem pojawił się po włączeniu GPU, sprawdź start na CPU. |
| Tekst się rozjeżdża | Sprawdź wersję utworu i liczbę refrenów. W ustawieniach możesz ponowić synchronizację z AI, przesunąć cały tekst lub poprawić czas początku wersu. |
| Mikrofon nie zbiera głosu lub wynik jest niski | Sprawdź uprawnienia witryny i urządzenie wejściowe w Windows. Użyj słuchawek, aby ograniczyć przesłuch z głośników. W ustawieniach dopasuj opóźnienie mikrofonu w ms. |
| Otwiera się inna biblioteka | Zatrzymaj poprzednią kopię aplikacji. Program korzysta ze stałego portu 8765. |

## Dane i kopie zapasowe

Po zamknięciu serwera skopiuj razem folder **`songs/`** i plik **`scores.sqlite3`**. Folder zawiera oryginały, podkłady, teksty i nuty, a baza przechowuje wyniki oraz zmienione tytuły. Ręczne korekty czasu są zapisane lokalnie w przeglądarce.

Repozytorium pomija te dane, pliki audio, modele, interpreter Pythona i środowiska z bibliotekami. Po sklonowaniu wykonaj instalację na nowym komputerze. Modele można pobrać ponownie.

## Licencja

Kod projektu jest dostępny na [licencji MIT](LICENSE). Modele, biblioteki, fonty i ikony mają własne licencje. Informacje o modelach znajdziesz pod linkami w tabeli, a licencje fontów i ikon w [static/](static/).
