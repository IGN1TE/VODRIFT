"""Model-agnostic detector adapter contracts and fault-isolated execution.

Adapters may wrap local models, OCR, audio/vision systems, or deterministic
fixtures. This module does not ship or claim any gameplay classifier.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Iterable, Mapping, Sequence

from app.engine.detectors import Detection


@dataclass(frozen=True)
class DetectorCapability:
    """Describes what an adapter can attempt, not its measured accuracy."""

    event_kinds: tuple[str, ...]
    modalities: tuple[str, ...]
    requires_gpu: bool = False
    description: str = ""

    def __post_init__(self) -> None:
        if not self.event_kinds or any(not item.strip() for item in self.event_kinds):
            raise ValueError("Detector capabilities must declare event kinds.")
        if not self.modalities or any(not item.strip() for item in self.modalities):
            raise ValueError("Detector capabilities must declare modalities.")


@dataclass(frozen=True)
class DetectorBatch:
    """One registry execution result, including unavailable and failed adapters."""

    detections: tuple[Detection, ...] = ()
    unavailable: tuple[str, ...] = ()
    errors: Mapping[str, str] = field(default_factory=dict)


class DetectorAdapter:
    """Base class for optional, lazily initialized detector integrations."""

    name = "unnamed"
    version = "1"
    capability = DetectorCapability(("unknown",), ("unknown",))

    def is_available(self) -> bool:
        """Return whether required model/runtime dependencies are available."""
        return True

    def detect(
        self, media_path: str, context: Mapping[str, Any] | None = None
    ) -> Sequence[Detection]:
        """Return timestamped evidence; implementations should load models lazily."""
        raise NotImplementedError


class DetectorRegistry:
    """Register optional adapters and run them without failing the whole batch."""

    def __init__(self) -> None:
        self._adapters: dict[str, DetectorAdapter] = {}

    def register(self, adapter: DetectorAdapter) -> None:
        name = getattr(adapter, "name", "")
        version = getattr(adapter, "version", "")
        capability = getattr(adapter, "capability", None)
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Detector adapter needs a non-empty name.")
        if name in self._adapters:
            raise ValueError(f"Detector adapter already registered: {name}")
        if not isinstance(version, str) or not version.strip():
            raise ValueError("Detector adapter needs a version.")
        if not isinstance(capability, DetectorCapability):
            raise ValueError("Detector adapter needs a DetectorCapability.")
        if not callable(getattr(adapter, "detect", None)) or not callable(
            getattr(adapter, "is_available", None)
        ):
            raise ValueError("Detector adapter must implement detect and is_available.")
        self._adapters[name] = adapter

    def capabilities(self) -> dict[str, dict[str, Any]]:
        """Return declared capabilities without loading optional model runtimes."""
        return {
            name: {
                "version": adapter.version,
                "event_kinds": list(adapter.capability.event_kinds),
                "modalities": list(adapter.capability.modalities),
                "requires_gpu": adapter.capability.requires_gpu,
                "description": adapter.capability.description,
            }
            for name, adapter in sorted(self._adapters.items())
        }

    def run(
        self,
        media_path: str,
        *,
        context: Mapping[str, Any] | None = None,
        names: Iterable[str] | None = None,
    ) -> DetectorBatch:
        if not isinstance(media_path, str) or not media_path.strip():
            raise ValueError("A media path is required.")
        selected = list(names) if names is not None else sorted(self._adapters)
        unknown = [name for name in selected if name not in self._adapters]
        if unknown:
            raise ValueError(f"Unknown detector adapter(s): {', '.join(unknown)}")

        detections: list[Detection] = []
        unavailable: list[str] = []
        errors: dict[str, str] = {}
        for name in selected:
            adapter = self._adapters[name]
            try:
                if not adapter.is_available():
                    unavailable.append(name)
                    continue
                output = adapter.detect(media_path, context=context)
                if output is None or isinstance(output, (str, bytes)):
                    raise TypeError("Detector must return a sequence of Detection records.")
                for item in output:
                    if not isinstance(item, Detection):
                        raise TypeError("Detector returned a non-Detection result.")
                    metadata = dict(item.metadata)
                    metadata.setdefault("adapter_name", name)
                    metadata.setdefault("adapter_version", adapter.version)
                    detections.append(replace(item, metadata=metadata))
            except Exception as exc:  # isolate one optional adapter from the batch
                errors[name] = f"{type(exc).__name__}: {exc}"
        detections.sort(key=lambda item: (item.start_seconds, item.end_seconds, item.kind))
        return DetectorBatch(tuple(detections), tuple(unavailable), errors)
