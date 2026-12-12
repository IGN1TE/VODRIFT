"""Permission-declared local plugin registry; plugins are not auto-executed."""
from __future__ import annotations
from dataclasses import dataclass

ALLOWED_PERMISSIONS={"read_library","write_outputs","network","publish"}
@dataclass(frozen=True)
class PluginManifest:
    plugin_id:str
    version:str
    permissions:frozenset[str]
    entrypoint:str
    def validate(self)->None:
        if not self.plugin_id.strip() or not self.version.strip() or not self.entrypoint.strip():
            raise ValueError("Plugin id, version and entrypoint are required.")
        unknown=self.permissions-ALLOWED_PERMISSIONS
        if unknown: raise ValueError("Unknown plugin permissions: "+", ".join(sorted(unknown)))
        if "publish" in self.permissions and "network" not in self.permissions:
            raise ValueError("Publishing permission requires network permission.")
class PluginRegistry:
    def __init__(self): self._plugins={}
    def register(self,manifest:PluginManifest)->None:
        manifest.validate()
        if manifest.plugin_id in self._plugins: raise ValueError("Plugin is already registered.")
        self._plugins[manifest.plugin_id]=manifest
    def list(self)->list[PluginManifest]: return list(self._plugins.values())
    def authorize(self,plugin_id:str,permission:str)->bool:
        if permission not in ALLOWED_PERMISSIONS: raise ValueError("Unknown permission.")
        return permission in self._plugins[plugin_id].permissions
