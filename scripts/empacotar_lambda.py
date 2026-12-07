"""Gera o pacote .zip da API para a AWS Lambda (Python 3.13, arm64) sem tocar na AWS (D-040).

Na pasta api/:
    uv run --no-sync python scripts/empacotar_lambda.py

Saída em build/lambda/ (fora do Git): luzometro-api.zip e requirements.txt. As dependências
saem do uv.lock, com hashes, em wheels para Linux arm64, como no guia do uv para a Lambda; o
código vem de packages/luzometro-api/src. Mesmas entradas, mesmo .zip byte a byte: o
Terraform só publica de novo quando o conteúdo muda.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

API = Path(__file__).resolve().parents[1]
SOURCE = API / "packages" / "luzometro-api" / "src" / "luzometro_api"
BUILD = API / "build" / "lambda"
PLATFORM = "aarch64-manylinux2014"  # Lambda em arm64 (guia do uv para a AWS Lambda)
PYTHON = "3.13"
MB = 1024 * 1024
MAX_ZIPPED = 50 * MB  # envio direto pela API da Lambda
MAX_UNZIPPED = 250 * MB  # conteúdo descompactado, camadas incluídas
FIXED_TIME = (1980, 1, 1, 0, 0, 0)  # data fixa nas entradas: o .zip não muda à toa
SKIP_TOP = {"bin"}  # scripts de linha de comando das dependências: a Lambda não usa


def _uv() -> str:
    uv = os.environ.get("UV") or shutil.which("uv")
    if uv is None:
        sys.exit("uv não encontrado: rode pelo `uv run` ou ponha o uv no PATH.")
    return uv


def _run(*args: str) -> None:
    print("+", " ".join(args), flush=True)
    subprocess.run(args, check=True, cwd=API)


def _install(uv: str, target: Path) -> None:
    requirements = BUILD / "requirements.txt"
    _run(
        uv, "export", "--package", "luzometro-api", "--frozen", "--no-dev",
        "--no-emit-workspace", "--output-file", str(requirements),
    )  # fmt: skip
    _run(
        uv, "pip", "install", "--no-installer-metadata", "--no-compile-bytecode",
        "--only-binary", ":all:", "--python-platform", PLATFORM, "--python", PYTHON,
        "--target", str(target), "-r", str(requirements),
    )  # fmt: skip
    shutil.copytree(SOURCE, target / "luzometro_api", ignore=shutil.ignore_patterns("__pycache__"))


def _zip(folder: Path, archive: Path) -> int:
    """Entradas em ordem fixa, com data e permissão fixas. Devolve o tamanho descompactado."""
    files = sorted((p.relative_to(folder).as_posix(), p) for p in folder.rglob("*") if p.is_file())
    unzipped = 0
    with zipfile.ZipFile(archive, "w") as zf:
        for name, path in files:
            parts = name.split("/")
            if parts[0] in SKIP_TOP or "__pycache__" in parts:
                continue
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.external_attr = 0o644 << 16
            data = path.read_bytes()
            unzipped += len(data)
            zf.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return unzipped


def main() -> None:
    uv = _uv()
    shutil.rmtree(BUILD, ignore_errors=True)
    target = BUILD / "pacote"
    target.mkdir(parents=True)
    _install(uv, target)
    archive = BUILD / "luzometro-api.zip"
    unzipped = _zip(target, archive)
    zipped = archive.stat().st_size
    print(f"{archive.relative_to(API).as_posix()}: {zipped / MB:.1f} MB compactado, ", end="")
    print(f"{unzipped / MB:.1f} MB descompactado")
    print(f"sha256 {hashlib.sha256(archive.read_bytes()).hexdigest()}")
    if zipped > MAX_ZIPPED or unzipped > MAX_UNZIPPED:
        sys.exit("Pacote acima dos limites da Lambda: 50 MB compactado ou 250 MB descompactado.")


if __name__ == "__main__":
    main()
