"""Optional read-only Roblox binary scan projection using an explicitly chosen Lune."""
from contextlib import contextmanager
from pathlib import Path
from importlib.resources import files
import shutil
import subprocess
import tempfile

MAX_INPUT_BYTES = 64 * 1024 * 1024
# Emits only properties that the scanner uses, not Script.Source or unrelated
# assets. The parser does not execute scripts contained in the place/model.
_CONVERT = files("placesentry_assets").joinpath("convert.luau").read_text(encoding="utf-8")

@contextmanager
def xml_input(path: Path, lune: str | None = None):
    """Yield (XML path, format label); temporary projection discarded on return.

    The binary projection is a scan-only representation (not a lossless export
    and not suitable for loading into Studio). Project scripts are not executed.
    The explicitly selected executable is trusted, not a security sandbox.
    """
    suffix = path.suffix.lower()
    if suffix not in {".rbxl", ".rbxm"}:
        yield path, "studio-xml"
        return
    if not lune:
        raise ValueError("Binary place/model requires --lune <path-to-lune> or a Studio XML export (.rbxlx/.rbxmx).")
    src = path.resolve(strict=True)
    if not src.is_file():
        raise ValueError("Binary source must be a file.")
    if src.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError("Binary place/model exceeds the 64 MiB input limit.")
    executable = shutil.which(lune)
    if not executable:
        raise ValueError("Lune executable not found. Supply an installed compatible binary with --lune.")
    executable = str(Path(executable).resolve())
    with tempfile.TemporaryDirectory(prefix="placesentry-conversion-") as directory:
        root = Path(directory)
        script = root / "convert.luau"
        target = root / "scan-projection.rbxlx"
        script.write_text(_CONVERT, encoding="utf-8")
        try:
            result = subprocess.run([executable, "run", str(script), str(src), str(target), suffix],
                                    cwd=root, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=90, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Lune conversion exceeded 90 seconds; try Studio XML export.") from exc
        if result.returncode != 0 or not target.is_file():
            raise ValueError("Lune could not project this binary. Use a compatible Lune version or export XML in Studio.")
        if target.stat().st_size > MAX_INPUT_BYTES:
            raise ValueError("Converted XML exceeds the 64 MiB scan limit.")
        yield target, "lune-binary-projection"
