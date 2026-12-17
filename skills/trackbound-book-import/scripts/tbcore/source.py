"""The bytes of an image (or the cover) named in the inventory - from the
EPUB, or from the files inspect_pdf.py wrote into the work folder."""
import zipfile
from pathlib import Path


class Source:
    def __init__(self, bookinfo: dict, work: Path):
        src = bookinfo.get("source") or {"type": "epub", "path": bookinfo.get("epub")}
        self.type, self.path, self.work = src["type"], src["path"], Path(work)
        self._zip = zipfile.ZipFile(self.path) if self.type == "epub" else None

    def read(self, name: str) -> bytes:
        if self._zip is not None:
            return self._zip.read(name)
        # PDF: images were written to <work>/images/ by inspect_pdf.py
        return (self.work / name).read_bytes()
