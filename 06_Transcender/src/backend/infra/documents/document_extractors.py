"""Extract text from images and PDF documents using native text and OCR."""

import logging
import os
from typing import Any

import pymupdf
from PIL import Image
from paddleocr import PaddleOCR


logger = logging.getLogger(__name__)

logging.getLogger("ppocr").setLevel(logging.ERROR)

_ocr_engine: PaddleOCR | None = None


def extract_text_from_image(file_path: str) -> str:
    """Extract image text with PaddleOCR and remove consecutive duplicate lines."""

    path_to_process = _optimize_image_for_ocr(file_path)

    try:
        ocr_engine	= _get_ocr_engine()
        ocr_results	= ocr_engine.ocr(path_to_process)

        extracted_lines: list[str] = []
        _collect_ocr_text(ocr_results, extracted_lines)

        # Remove consecutive duplicates while preserving their original order.
        unique_lines: list[str] = []
        for line in extracted_lines:
            if not unique_lines or unique_lines[-1] != line:
                unique_lines.append(line)

        return "\n".join(unique_lines)
    except Exception as error:
        raise RuntimeError(f"Critical error in the PaddleOCR engine: {error}") from error
    
    finally:
        if path_to_process != file_path:
            try:
                os.remove(path_to_process)
            except FileNotFoundError:
                pass
            except OSError:
                logger.exception("Could not delete the optimized temporary image." )


def extract_text_from_pdf(file_path: str) -> str:
    """Extract native PDF text, falling back to OCR on the first page."""

    pdf_document = pymupdf.open(file_path)

    try:
        if len(pdf_document) == 0:
            raise ValueError("The PDF contains no pages.")
        
        accumulated_text = ""

        for page in pdf_document:
            accumulated_text += page.get_text()

        if len(accumulated_text.strip()) > 50:
            return accumulated_text.strip()

        first_page_pixmap = pdf_document.load_page(0).get_pixmap(dpi=200)
        temporary_image_path = f"{file_path}_temp.png"

        try:
            first_page_pixmap.save(temporary_image_path)
        except Exception:
            # Remove any partial image without masking the original save error.
            try:
                os.remove(temporary_image_path)
            except FileNotFoundError:
                pass
            except OSError:
                logger.exception("Could not delete the partial temporary PDF image.")
            raise
    finally:
        pdf_document.close()

    try:
        return extract_text_from_image(temporary_image_path)
    finally:
        try:
            os.remove(temporary_image_path)
        except FileNotFoundError:
            pass
        except OSError:
            logger.exception( "Could not delete the temporary PDF image." )


def _get_ocr_engine() -> PaddleOCR:
    """Initialize the shared OCR engine on first use and reuse it afterward."""

    global _ocr_engine

    if _ocr_engine is None:
        _ocr_engine = PaddleOCR(use_angle_cls=True, lang="es", enable_mkldnn=False)

    return _ocr_engine


def _optimize_image_for_ocr(file_path: str, max_dimension: int = 2000) -> str:
    """Resize large images for OCR, falling back to the original file on failure."""

    try:
        with Image.open(file_path) as image_file:
            width, height = image_file.size

            if max(width, height) > max_dimension:
                scale_factor = max_dimension / float(max(width, height))
                resized_image = image_file.resize(
                    (int(width * scale_factor), int(height * scale_factor)),
                    Image.Resampling.LANCZOS,
                )
                optimized_image_path = f"{file_path}_opt.jpg"

                try:
                    resized_image.convert("RGB").save(optimized_image_path, "JPEG", quality=90)
                except Exception:
                    # Remove any partial image before falling back to the original.
                    try:
                        os.remove(optimized_image_path)
                    except FileNotFoundError:
                        pass
                    except OSError:
                        logger.exception( "Could not delete the partial optimized image." )
                    raise

                return optimized_image_path
    except Exception as error:
        logger.warning(f"Could not optimize the image for OCR. error={error}")

    return file_path


def _collect_ocr_text(raw_data: Any, extracted_text_list: list[str]) -> None:
    """Collect text recursively from the supported OCR response structures."""

    if isinstance(raw_data, str):
        cleaned_text = raw_data.strip()
        if len(cleaned_text) > 1 and not cleaned_text.startswith("http"):
            extracted_text_list.append(cleaned_text)
    elif isinstance(raw_data, dict):
        for key in ("transcription", "text", "rec_text", "words"):
            if key in raw_data:
                _collect_ocr_text(raw_data[key], extracted_text_list)

        for value in raw_data.values():
            if isinstance(value, (list, tuple, dict)):
                _collect_ocr_text(value, extracted_text_list)
    elif isinstance(raw_data, (list, tuple)):
        if len(raw_data) == 2 and isinstance(raw_data[0], str) and isinstance(raw_data[1], (float, int)):
            extracted_text_list.append(raw_data[0].strip())
        else:
            for item in raw_data:
                _collect_ocr_text(item, extracted_text_list)
