"""Local model profiles. Secrets are write-only to the UI, DPAPI at rest on Windows."""
from __future__ import annotations

import base64
from copy import deepcopy
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
import secrets
from threading import RLock

from .analytics import QueryError

PROVIDERS = {
    "openai": {"label":"OpenAI / ChatGPT 模型", "protocol":"responses", "endpoints":["https://api.openai.com/v1/responses"], "models_endpoint":"https://api.openai.com/v1/models", "suggestions":[]},
    "anthropic": {"label":"Claude / Anthropic", "protocol":"anthropic", "endpoints":["https://api.anthropic.com/v1/messages"], "models_endpoint":"https://api.anthropic.com/v1/models", "suggestions":["claude-haiku-5-5","claude-sonnet-5-5","claude-sonnet-4-6"]},
    "alibaba": {"label":"阿里雲 / 百煉", "protocol":"chat_completions", "endpoints":["https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions","https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions","https://dashscope-us.aliyuncs.com/compatible-mode/v1/chat/completions","https://cn-hongkong.dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"], "suggestions":[]},
    "deepseek": {"label":"DeepSeek", "protocol":"chat_completions", "endpoints":["https://api.deepseek.com/chat/completions"], "models_endpoint":"https://api.deepseek.com/models", "suggestions":[]},
}


class SecretVault:
    persistent = os.name=="nt"

    @staticmethod
    def _crypt(data, decrypt=False):
        if os.name!="nt":
            raise QueryError("此系統無 Windows DPAPI，金鑰僅能暫存記憶體。")
        class Blob(ctypes.Structure):
            _fields_ = [("cbData",wintypes.DWORD),("pbData",ctypes.POINTER(ctypes.c_ubyte))]
        buffer = ctypes.create_string_buffer(data)
        source = Blob(len(data),ctypes.cast(buffer,ctypes.POINTER(ctypes.c_ubyte)))
        target = Blob()
        crypt = ctypes.WinDLL("crypt32",use_last_error=True)
        kernel = ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree.restype = ctypes.c_void_p
        if decrypt:
            fn = crypt.CryptUnprotectData
            fn.argtypes = [ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
            ok = fn(ctypes.byref(source),None,None,None,None,1,ctypes.byref(target))
        else:
            fn = crypt.CryptProtectData
            fn.argtypes = [ctypes.POINTER(Blob),wintypes.LPCWSTR,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
            ok = fn(ctypes.byref(source),"production-llm",None,None,None,1,ctypes.byref(target))
        if not ok:
            raise QueryError("Windows 金鑰保護失敗；未改用明文保存。請確認目前 Windows 帳號。")
        try:
            return ctypes.string_at(target.pbData,target.cbData)
        finally:
            kernel.LocalFree(ctypes.cast(target.pbData,ctypes.c_void_p))

    def protect(self, value):
        return base64.b64encode(self._crypt(value.encode())).decode()

    def unprotect(self, value):
        try:
            return self._crypt(base64.b64decode(value,validate=True),True).decode()
        except (ValueError,UnicodeError):
            raise QueryError("無法解開此模型金鑰，請重新輸入。") from None


class ModelStore:
    def __init__(self, path, *, vault=None, initial=None):
        self.path = Path(path)
        self.vault = vault or SecretVault()
        self.lock = RLock()
        self.revision = secrets.token_hex(8)
        self.memory_keys = {}
        self.profiles = {}
        self.default_id = ""
        if self.path.is_file():
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                for item in saved["profiles"]:
                    self._validate(item)
                    if item["id"] in self.profiles:
                        raise ValueError()
                    self.profiles[item["id"]] = item
                self.default_id = saved.get("default_id","")
            except (ValueError,KeyError,TypeError):
                raise QueryError("本機模型設定檔無效；請還原設定，不會自動覆寫。") from None
        for item in (initial or []) if not self.path.is_file() else []:
            if item.get("protocol")=="local":
                continue
            self._validate(item)
            self.profiles.setdefault(item["id"],deepcopy(item))
        if self.default_id not in self.profiles:
            self.default_id = next(iter(self.profiles),"")

    @staticmethod
    def _validate(item):
        if isinstance(item,dict) and set(item)-{"id","provider","protocol","label","model","endpoint","key_blob","api_key_env","thinking_mode"}:
            raise QueryError("模型設定檔含未知欄位；不接受明文金鑰欄位。")
        if not isinstance(item,dict) or item.get("provider") not in PROVIDERS:
            raise QueryError("請選擇支援的供應商。")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}",item.get("id","")):
            raise QueryError("模型設定 ID 不合法。")
        for key in ("label","model"):
            value = item.get(key,"")
            if not isinstance(value,str) or not value.strip() or len(value)>150 or any(ord(c)<32 for c in value):
                raise QueryError("顯示名稱與模型 ID 必須為 1～150 字。")
        provider = PROVIDERS[item["provider"]]
        if item.get("endpoint") not in provider["endpoints"]:
            raise QueryError("端點不屬於此供應商的核准清單。")
        if item.get("protocol") != provider["protocol"]:
            raise QueryError("模型協定與供應商不符。")
        if not isinstance(item.get("thinking_mode","default"),str) or item.get("thinking_mode","default") not in {"default","off"}:
            raise QueryError("思考模式不支援。")
        if item.get("thinking_mode")=="off" and item["provider"]!="alibaba":
            raise QueryError("此思考模式選項僅適用阿里雲。")
        if "key_blob" in item and (not isinstance(item["key_blob"],str) or len(item["key_blob"])>65536):
            raise QueryError("加密金鑰格式無效。")
        if "api_key_env" in item and (not isinstance(item["api_key_env"],str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,100}",item["api_key_env"])):
            raise QueryError("金鑰環境變數名稱不合法。")

    def _persist(self):
        # Save metadata plus encrypted blobs only; no key is serialized in plaintext.
        self.path.parent.mkdir(parents=True,exist_ok=True)
        temp = self.path.with_name(self.path.name+"."+secrets.token_hex(5)+".tmp")
        saved = {"version":1,"default_id":self.default_id,"profiles":list(self.profiles.values())}
        try:
            with temp.open("x",encoding="utf-8") as f:
                json.dump(saved,f,ensure_ascii=False,indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp,self.path)
        finally:
            if temp.exists():
                temp.unlink()

    def _has_key(self,item):
        return bool(item.get("key_blob") or self.memory_keys.get(item["id"]) or os.getenv(item.get("api_key_env", "")))

    def public(self):
        with self.lock:
            return {"profiles":[{"id":p["id"],"provider":p["provider"],"label":p["label"],"model":p["model"],
                    "endpoint":p["endpoint"],"enabled":self._has_key(p),"has_key":self._has_key(p),"external":True,
                    "thinking_mode":p.get("thinking_mode","default"),"is_default":p["id"]==self.default_id} for p in self.profiles.values()],
                    "default_id":self.default_id,"providers":deepcopy(PROVIDERS),
                    "key_storage":"Windows DPAPI 加密" if self.vault.persistent else "僅記憶體；重啟後需重填金鑰"}

    def get(self,model_id=None):
        with self.lock:
            item = deepcopy(self.profiles.get(model_id or self.default_id))
            if item is None:
                raise QueryError("尚未設定可用模型，請按「模型設定」新增 API Key 與模型 ID。")
            key = self.memory_keys.get(item["id"]) or os.getenv(item.get("api_key_env",""),"")
            if item.get("key_blob"):
                key = self.vault.unprotect(item["key_blob"])
            if not key:
                raise QueryError("此設定尚未提供 API Key，請開啟模型設定。")
            item.pop("key_blob",None)
            item["api_key"] = key
            item["enabled"] = True
            return item

    def save(self,data):
        if not isinstance(data,dict) or set(data)-{"id","provider","label","model","endpoint","api_key","is_default","clear_key","thinking_mode"}:
            raise QueryError("模型設定含未知欄位。")
        with self.lock:
            profile_id = data.get("id") or "m_"+secrets.token_hex(8)
            if not isinstance(profile_id,str):
                raise QueryError("模型設定 ID 不合法。")
            old = self.profiles.get(profile_id,{})
            if not old and len(self.profiles)>=20:
                raise QueryError("最多可儲存20組模型設定，請先移除不用的設定。")
            if data.get("id") and not old:
                raise QueryError("模型設定已移除，請重新整理。")
            provider_id = data.get("provider",old.get("provider"))
            if not isinstance(provider_id,str) or provider_id not in PROVIDERS:
                raise QueryError("供應商不支援。")
            provider = PROVIDERS[provider_id]
            if any(not isinstance(data.get(k,""),str) for k in ("label","model")):
                raise QueryError("顯示名稱與模型 ID 必須為文字。")
            item = {"id":profile_id,"provider":provider_id,"protocol":provider["protocol"],
                    "label":data.get("label"," ").strip(),"model":data.get("model"," ").strip(),
                    "endpoint":data.get("endpoint",provider["endpoints"][0]),"thinking_mode":data.get("thinking_mode","default")}
            self._validate(item)
            for flag in ("is_default","clear_key"):
                if flag in data and type(data[flag]) is not bool:
                    raise QueryError("模型設定旗標不合法。")
            key = data.get("api_key","")
            if not isinstance(key,str) or len(key)>4096 or any(ord(c)<33 or ord(c)>126 for c in key):
                raise QueryError("API Key 格式無效，請勿包含空白／換行。")
            same_destination = old.get("provider")==provider_id and old.get("endpoint")==item["endpoint"]
            if not key and not data.get("clear_key") and old and not same_destination:
                raise QueryError("變更供應商／地區時請重新輸入對應金鑰，避免將舊金鑰送到其他端點。")
            if same_destination and not data.get("clear_key"):
                for k in ("key_blob","api_key_env"):
                    if k in old:
                        item[k] = old[k]
            new_memory = dict(self.memory_keys)
            if key:
                item.pop("api_key_env",None)
                if self.vault.persistent:
                    item["key_blob"] = self.vault.protect(key)
                    new_memory.pop(profile_id,None)
                else:
                    item.pop("key_blob",None)
                    new_memory[profile_id] = key
            elif data.get("clear_key"):
                new_memory.pop(profile_id,None)
            before = (deepcopy(self.profiles),self.default_id,self.memory_keys)
            self.profiles[profile_id] = item
            self.memory_keys = new_memory
            if data.get("is_default") or not self.default_id:
                self.default_id = profile_id
            try:
                self._persist()
            except OSError:
                self.profiles,self.default_id,self.memory_keys = before
                raise QueryError("模型設定無法保存，請確認設定目錄可寫入。") from None
            self.revision = secrets.token_hex(8)
            return self.public()

    def discovery_config(self,data):
        """Use a draft key for a models-list GET without saving it or sending DB data."""
        if not isinstance(data,dict) or set(data)-{"provider","endpoint","api_key","profile_id"}:
            raise QueryError("模型清單參數不合法。")
        provider_id=data.get("provider")
        if not isinstance(provider_id,str) or provider_id not in PROVIDERS:
            raise QueryError("供應商不支援。")
        item={"id":"discovery","provider":provider_id,"label":"模型清單","model":"discovery", "endpoint":data.get("endpoint"),"protocol":PROVIDERS[provider_id]["protocol"]}
        self._validate(item)
        key=data.get("api_key","")
        if not isinstance(key,str) or len(key)>4096 or any(ord(c)<33 or ord(c)>126 for c in key):
            raise QueryError("API Key 格式無效。")
        if not key:
            profile_id=data.get("profile_id")
            if not isinstance(profile_id,str):
                raise QueryError("請先輸入 API Key。")
            old=self.get(profile_id)
            if old["provider"]!=item["provider"] or old["endpoint"]!=item["endpoint"]:
                raise QueryError("端點已變更，請重新提供對應金鑰。")
            key=old["api_key"]
        item["api_key"]=key
        return item

    def delete(self,profile_id):
        with self.lock:
            if profile_id not in self.profiles:
                raise QueryError("找不到模型設定。")
            before = (deepcopy(self.profiles),self.default_id,dict(self.memory_keys))
            del self.profiles[profile_id]
            self.memory_keys.pop(profile_id,None)
            if self.default_id==profile_id:
                self.default_id = next(iter(self.profiles),"")
            try:
                self._persist()
            except OSError:
                self.profiles,self.default_id,self.memory_keys = before
                raise QueryError("模型設定無法保存。") from None
            self.revision = secrets.token_hex(8)
            return self.public()
