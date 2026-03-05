"""Local inference client for Cosmos Reason2 via transformers + MPS/CUDA/CPU.

Loads the model directly from HuggingFace hub cache and runs inference
locally without any cloud API. Intended for Apple Silicon (MPS) and CUDA.
"""

import asyncio
import logging
import os

from src.exceptions import ReasoningError
from src.reasoning.parser import parse_cosmos_json, split_reasoning

try:
    import torch
    import transformers
except ImportError:
    torch = None  # type: ignore[assignment]
    transformers = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)


def detect_device(config_backend: str | None = None) -> str:
    """Auto-detect compute device: cuda > mps > cpu.

    Args:
        config_backend: If set, use this device instead of auto-detection.
                        Pass "auto" or None to auto-detect.

    Returns:
        Device string like "cuda:0", "mps", or "cpu".
    """
    if config_backend and config_backend != "auto":
        return config_backend
    if torch is None:
        return "cpu"
    if torch.cuda.is_available():
        return "cuda:0"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class LocalCosmosClient:
    """Local inference client for NVIDIA Cosmos Reason2 via transformers."""

    def __init__(
        self,
        model_name: str = "nvidia/Cosmos-Reason2-8B",
        device: str | None = None,
    ):
        """Initialise the local client.

        Args:
            model_name: HuggingFace model identifier or local path.
            device: Target device string. Auto-detects if None.
        """
        self.model_name = model_name
        self._requested_device = device
        self.device: str | None = None
        self.model = None
        self.processor = None

    def load_model(self) -> None:
        """Load model and processor via transformers with auto device detection.

        Raises:
            ReasoningError: If torch/transformers are not installed, or model
                            loading fails.
        """
        if torch is None or transformers is None:
            raise ReasoningError(
                "torch and transformers required for local mode. "
                "Install: pip install torch transformers"
            )

        self.device = detect_device(self._requested_device)

        if self.device == "mps":
            os.environ["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"
            logger.info("MPS backend selected — PYTORCH_ENABLE_MPS_FALLBACK=1 set")

        dtype_str = "float16"
        dtype = getattr(torch, dtype_str, torch.float16)

        load_kwargs: dict = {
            "torch_dtype": dtype,
            "device_map": self.device,
        }

        logger.info("Loading %s on %s ...", self.model_name, self.device)
        self.model = transformers.Qwen3VLForConditionalGeneration.from_pretrained(
            self.model_name, **load_kwargs
        )
        self.processor = transformers.AutoProcessor.from_pretrained(self.model_name)
        logger.info("Model loaded successfully on %s", self.device)

    def _run_inference(self, prompt: str, images: list[bytes] | None = None) -> str:
        """Run synchronous inference and return raw text response.

        Supports multi-image input for VLM pattern comparison.
        Falls back to top-3 images on OOM, then single image.

        Args:
            prompt: Text prompt for the model.
            images: Optional list of PNG image bytes.

        Returns:
            Raw decoded text output from the model.

        Raises:
            ReasoningError: If the model is not loaded.
        """
        if self.model is None or self.processor is None:
            raise ReasoningError("Model not loaded. Call load_model() first.")

        # Try with all images, fallback on OOM
        image_lists = [images] if images else [None]
        if images and len(images) > 3:
            image_lists.append(images[:3])  # OOM fallback: top-3 only
        if images and len(images) > 1:
            image_lists.append(images[:1])  # Final fallback: single image

        for idx, attempt_images in enumerate(image_lists):
            try:
                return self._inference_with_images(prompt, attempt_images)
            except (torch.cuda.OutOfMemoryError, RuntimeError) as e:
                is_last = idx == len(image_lists) - 1
                if "out of memory" in str(e).lower() and not is_last:
                    next_images = image_lists[idx + 1]
                    logger.warning(
                        "OOM with %d images, falling back to %d",
                        len(attempt_images) if attempt_images else 0,
                        len(next_images) if next_images else 0,
                    )
                    if hasattr(torch.cuda, "empty_cache"):
                        torch.cuda.empty_cache()
                    continue
                raise

    def _inference_with_images(self, prompt: str, images: list[bytes] | None) -> str:
        """Run inference with a specific set of images."""
        content: list[dict] = []
        if images:
            for img in images:
                content.append({"type": "image", "image": img})
        content.append({"type": "text", "text": prompt})

        messages = [{"role": "user", "content": content}]

        text = self.processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )

        proc_kwargs: dict = {"text": [text], "padding": True, "return_tensors": "pt"}
        if images:
            from PIL import Image as PILImage
            import io

            pil_images = [PILImage.open(io.BytesIO(img)) for img in images]
            proc_kwargs["images"] = pil_images

        inputs = self.processor(**proc_kwargs)
        inputs = {k: v.to(self.device) if hasattr(v, "to") else v for k, v in inputs.items()}

        with torch.no_grad():
            output_ids = self.model.generate(
                **inputs,
                max_new_tokens=2048,
                do_sample=False,
            )

        input_len = inputs["input_ids"].shape[1]
        new_tokens = output_ids[0][input_len:]
        return self.processor.decode(new_tokens, skip_special_tokens=True)

    @property
    def is_available(self) -> bool:
        """True if the model has been loaded and is ready for inference."""
        return self.model is not None and self.processor is not None

    @property
    def backend_display_name(self) -> str:
        """Human-readable description of the active VLM backend."""
        device = self.device or "unknown"
        return f"Cosmos Reason2 8B (HuggingFace local \u2014 {device})"

    async def call(
        self,
        prompt: str,
        max_tokens: int = 4096,
        images: list[bytes] | None = None,
    ) -> str:
        """Send a prompt to the local model and return raw response text.

        Runs synchronous inference in a thread pool to avoid blocking the
        event loop.

        Args:
            prompt: The user prompt text.
            max_tokens: Currently unused (max_new_tokens is fixed at 2048
                        in _run_inference). Reserved for API compatibility.
            images: Optional list of PNG image bytes for multimodal input.

        Returns:
            Raw response text from the model.

        Raises:
            ReasoningError: If the model is not loaded.
        """
        return await asyncio.to_thread(self._run_inference, prompt, images)

    async def call_and_parse(
        self,
        prompt: str,
        expected_type: str = "object",
        max_tokens: int = 4096,
        images: list[bytes] | None = None,
    ) -> tuple[str, dict | list]:
        """Call the model, split chain-of-thought, and parse JSON from the answer.

        Args:
            prompt: The user prompt text.
            expected_type: Either "object" (dict) or "array" (list).
            max_tokens: Passed through to call().
            images: Optional list of PNG image bytes for multimodal input.

        Returns:
            ``(chain_of_thought, parsed_json)`` tuple.
        """
        raw = await self.call(prompt, max_tokens=max_tokens, images=images)
        thinking, answer = split_reasoning(raw)
        parsed = parse_cosmos_json(answer, expected_type)
        return thinking, parsed
