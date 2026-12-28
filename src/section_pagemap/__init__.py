"""Framework Section Anything — PDFs longos divididos por seção com página física e impressa conferíveis."""

__version__ = "0.2.0"

from .pagemap import construir_pagemap
from .segment import montar_chunks, obter_base
from .verify import VerificadorPDF

__all__ = ["construir_pagemap", "montar_chunks", "obter_base", "VerificadorPDF", "__version__"]
