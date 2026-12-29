from collections.abc import Sequence

import requests
from PIL import Image

from ..config import NineRouterProviderConfig
from ..models import AiModel, ProviderModel
from .base import BaseProvider, ProviderError, image_input, load_image_from_uri


class NineRouterProvider(BaseProvider):
    """9Router speaks the OpenAI images API, but takes the input images of an edit as JSON on the generations endpoint."""

    def __init__(self, config: NineRouterProviderConfig, model: AiModel):
        if not config.api_key.get_secret_value():
            raise ProviderError("9Router API key is missing")

        if model.ninerouter is None:
            raise ProviderError(f"the model {model.name} is not available on 9Router, select another model")

        self._config = config
        self._model = model
        self._provider_model: ProviderModel = model.ninerouter

    @property
    def cache_identifier(self) -> str:
        return f"9router:{self._provider_model.model_id}"

    def restyle(self, jpeg: bytes, prompt: str, negative_prompt: str, references: Sequence[bytes] = ()) -> Image.Image:
        cfg = self._config
        model = self._provider_model
        payload = {
            **model.extra_params,
            "model": model.model_id,
            "prompt": prompt,
            model.image_param_name: image_input(jpeg, references, model, self._model.name),
        }
        if self.output_size:
            payload["size"] = "{}x{}".format(*self.output_size)

        # 9Router shows the complete address of the endpoint to copy, so accept it as well as the base URL.
        base_url = str(cfg.base_url).rstrip("/").removesuffix("/images/generations")
        r = requests.post(
            f"{base_url}/images/generations",
            json=payload,
            headers={"Authorization": f"Bearer {cfg.api_key.get_secret_value()}"},
            timeout=cfg.timeout,
        )
        if not r.ok:
            raise ProviderError(f"9Router request failed with status {r.status_code}: {r.text[:300]}")

        try:
            encoded = r.json()["data"][0]["b64_json"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"unexpected 9Router response: {r.text[:300]}") from exc

        return load_image_from_uri(f"data:image/png;base64,{encoded}", cfg.timeout)
