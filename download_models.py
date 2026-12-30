"""Install RUDE's pinned models and native cover renderers with SHA-256 verification."""
import hashlib
import shutil
import zipfile
from pathlib import Path
import tempfile
from urllib.request import urlopen

MODELS = Path(__file__).resolve().parent / "models"
COVER = "Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/2c4055b12046f11709e9df2c122e59ffbdc2f900"
VOCAL = "seanghay/uvr_models/resolve/6f4fc0cfb0717c9033ffed12471a53008f145b20"
WHISPER = "Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120"
EN = "Xenova/wav2vec2-base-960h/resolve/a19f851b3d42865797e410752b4c570c871e4825"
PL = "XDcobra/wav2vec2-large-xlsr-53-polish-ONNX/resolve/c420ac06eb77821c07b20687108f2508ceea7d52"

ENGINES = [
    ("sd", "https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1352-400a530/sd-master-400a530-bin-win-vulkan-x64.zip", "8deed846e8ca3d3aff009f64bbde37b23719b9484e8fd091382640bfecce694a"),
    ("llama", "https://github.com/ggml-org/llama.cpp/releases/download/b13815/llama-b13815-bin-win-cpu-x64.zip", "2c92dcb51639d40a952dacadcb2b14f92a65e2521663626fe9dc83024a391f71"),
]

# Local path, remote path, expected SHA-256
FILES = [
    ("art/realistic.safetensors", "SG161222/Realistic_Vision_V5.1_noVAE/resolve/1e9f017a7b1eaefb63a1900ea6c5953d2739fd21/Realistic_Vision_V5.1_fp16-no-ema.safetensors", "99a75a901f4fec732056930a89fa34cf360f6f72d75ce5bf333ddf82adf8dd2a"),
    ("art/qwen.gguf", "unsloth/Qwen3.5-2B-GGUF/resolve/f6d5376be1edb4d416d56da11e5397a961aca8ae/Qwen3.5-2B-Q4_K_M.gguf", "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"),
    ("covers/model.onnx", f"{COVER}/onnx/model_quantized.onnx", "66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc"),
    ("covers/tokenizer.json", f"{COVER}/tokenizer.json", "b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441"),
    ("vocal.onnx", f"{VOCAL}/Kim_Vocal_2.onnx", "ce74ef3b6a6024ce44211a07be9cf8bc6d87728cc852a68ab34eb8e58cde9c8b"),
    ("whisper/config.json", f"{WHISPER}/config.json", "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828"),
    ("whisper/model.bin", f"{WHISPER}/model.bin", "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
    ("whisper/tokenizer.json", f"{WHISPER}/tokenizer.json", "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
    ("whisper/vocabulary.txt", f"{WHISPER}/vocabulary.txt", "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
    ("english.json", f"{EN}/vocab.json", "4178db26b3c7570f6a47f14ac6a1c7b32950b8c2800fb097287e53776934f1c5"),
    ("english.onnx", f"{EN}/onnx/model_quantized.onnx", "cd5040c147381580ed73258143dd8e0c28e800a09e74ee42ee2b3e8cb4d760a3"),
    ("polish.LICENSE", f"{PL}/LICENSE", "609e2cb599f84aaa41d8ef29d8fdb04d164fab22e8d9292ca34a599d0f56a338"),
    ("polish.json", f"{PL}/vocab.json", "7e9b95fe2a6f6f038a84d85b460bdde230ce351a6e2177e8466c1de8e835a027"),
    ("polish.onnx", f"{PL}/onnx/model_int8.onnx", "49fff02709e585a98e3fc64c403f5c8a43b8a2224ab46e8ef256a10d4c26f2bb"),
]


def ensure_file(name, remote, expected):
    target = MODELS / name
    if target.is_file():
        with target.open("rb") as current:
            if hashlib.file_digest(current, "sha256").hexdigest() == expected:
                print(f"OK  {name}")
                return
        raise ValueError(f"{target} ma inną sumę SHA-256. Przenieś go do kopii zapasowej i ponów próbę.")

    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"Pobieranie  {name}", flush=True)
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        part = Path(temp) / "download.part"
        url = remote if remote.startswith("https://") else f"https://huggingface.co/{remote}"
        with urlopen(url, timeout=300) as response, part.open("wb") as out:
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != expected:
            raise ValueError(f"Błędna suma SHA-256 dla {name}. Ponów pobieranie.")
        part.rename(target)


def install_engine(name, url, expected, archive=None):
    dest = MODELS / "art" / name
    files = {"sd-cli.exe", "stable-diffusion.dll", "llama-completion.exe",
             "llama-completion-impl.dll", "llama-common.dll", "llama.dll", "libomp.dll", "mtmd.dll"}
    marker = dest / "installed.sha256"
    needed = ['sd-cli.exe', 'stable-diffusion.dll', 'ggml-vulkan.dll'] if name == 'sd' else [
        'llama-completion.exe', 'llama-completion-impl.dll', 'llama-common.dll', 'llama.dll']
    if marker.is_file() and marker.read_text("ascii") == expected and all(
            (dest / item).is_file() for item in needed + ['ggml.dll', 'ggml-base.dll']):
        return
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        if archive is None:
            archive = Path(temp) / "engine.zip"
            ensure_file(archive, url, expected)
        with archive.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError(f"Błędna suma SHA-256 dla {name}")
        with zipfile.ZipFile(archive) as package:
            for entry in package.namelist():
                if Path(entry).name != entry or entry in (".", ".."):
                    continue
                if entry in files or entry.startswith(("ggml-cpu-", "LICENSE")) or entry.endswith(".txt") or entry in (
                        'ggml.dll', 'ggml-base.dll', 'ggml-vulkan.dll'):
                    with package.open(entry) as src, (dest / entry).open("wb") as dst:
                        shutil.copyfileobj(src, dst)
        marker.write_text(expected, "ascii")


if __name__ == "__main__":
    for entry in FILES:
        try:
            ensure_file(*entry)
        except (OSError, ValueError) as error:
            raise SystemExit(f"Błąd przy {entry[0]} — {error}") from error
    for engine in ENGINES:
        try:
            install_engine(*engine)
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            raise SystemExit(f"Błąd instalacji {engine[0]} — {error}") from error
    print("Modele gotowe.")
