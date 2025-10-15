# prototipo_sin.py
import os
import json
import time
import uuid
from typing import Dict, Any, Optional

# --- STORE simple en memoria (simula metadata store / registry) ---
REGISTRY: Dict[str, Dict[str, Any]] = {}
CACHE: Dict[str, Dict[str, Any]] = {}

def now_ts():
    return int(time.time())

# --- PARSER básico de nombre SIN ---
def parse_name(name: str):
    # formato: tipo://scope/path
    try:
        typ, rest = name.split("://", 1)
        if "/" in rest:
            scope, path = rest.split("/", 1)
        else:
            scope, path = rest, ""
        return typ, scope, "/" + path if path else "/"
    except Exception:
        raise ValueError("Nombre SIN inválido")

# --- ADAPTERS ---
class Adapter:
    def resolve(self, scope, path) -> Optional[Dict[str, Any]]:
        raise NotImplementedError

class FileAdapter(Adapter):
    def resolve(self, scope, path):
        # scope: host:<hostname> or local
        # solo soporta local en este prototipo
        if not scope.startswith("local") and not scope.startswith("host:"):
            return None
        # mapear SIN path a ruta FS
        # ejemplo: file://local/etc/hosts -> /etc/hosts
        candidate = path
        if os.path.exists(candidate):
            st = os.stat(candidate)
            return {
                "name": f"file://{scope}{path}",
                "type": "file",
                "location": {"protocol": "file", "path": candidate},
                "metadata": {
                    "size": st.st_size,
                    "mtime": int(st.st_mtime),
                    "owner": st.st_uid,
                    "perm": oct(st.st_mode & 0o777)
                },
                "ttl": 60
            }
        return None

class ProcAdapter(Adapter):
    def resolve(self, scope, path):
        # proc://local/1234  -> /proc/1234
        if not scope.startswith("local"):
            return None
        try:
            pid = int(path.strip("/"))
            proc_path = f"/proc/{pid}"
            if os.path.exists(proc_path):
                # leemos cmdline
                with open(os.path.join(proc_path, "cmdline"), "rb") as f:
                    cmd = f.read().replace(b'\x00', b' ').decode().strip()
                return {
                    "name": f"proc://{scope}/{pid}",
                    "type": "proc",
                    "location": {"host": "local", "pid": pid},
                    "metadata": {"cmdline": cmd, "pid": pid},
                    "ttl": 5
                }
        except Exception:
            return None

class SvcAdapter(Adapter):
    def resolve(self, scope, path):
        # servicio simulado
        svc_name = path.strip("/")
        # simulamos lookup en REGISTRY 'services'
        key = f"svc://{scope}/{svc_name}"
        return REGISTRY.get(key)

# Adapter registry
ADAPTERS = {
    "file": FileAdapter(),
    "proc": ProcAdapter(),
    "svc": SvcAdapter()
}

# --- REGISTRY operations ---
def register(descriptor: Dict[str, Any]):
    name = descriptor["name"]
    REGISTRY[name] = descriptor
    REGISTRY[name]["_registered_at"] = now_ts()

def resolve(name: str) -> Dict[str, Any]:
    # cache check
    entry = CACHE.get(name)
    if entry:
        if now_ts() < entry["_cached_at"] + entry.get("ttl", 0):
            return entry["value"]
        else:
            del CACHE[name]
    # registry check
    if name in REGISTRY:
        val = REGISTRY[name]
        # cache it
        CACHE[name] = {"value": val, "_cached_at": now_ts(), "ttl": val.get("ttl", 60)}
        return val
    # parse and try adapters
    typ, scope, path = parse_name(name)
    adapter = ADAPTERS.get(typ)
    if adapter:
        val = adapter.resolve(scope, path)
        if val:
            # opcional registrar auto-discovery
            register(val)
            CACHE[name] = {"value": val, "_cached_at": now_ts(), "ttl": val.get("ttl", 60)}
            return val
    raise KeyError(f"Nombre no resuelto: {name}")

# --- DEMO ---
if __name__ == "__main__":
    # registrar servicio simulado
    svc_desc = {
        "name": "svc://local/httpd",
        "type": "svc",
        "location": {"protocol": "http", "host": "127.0.0.1", "port": 8080},
        "metadata": {"status": "running"},
        "ttl": 30
    }
    register(svc_desc)

    # resolvemos un archivo local (ajusta path a tu entorno)
    try:
        print("Resolviendo file://local/etc/hosts ...")
        r = resolve("file://local/etc/hosts")
        print(json.dumps(r, indent=2))
    except Exception as e:
        print("No se resolvió file:", e)

    # resolvemos un proceso (ajusta PID)
    try:
        some_pid = str(os.getpid())
        print(f"\nResolviendo proc://local/{some_pid} ...")
        p = resolve(f"proc://local/{some_pid}")
        print(json.dumps(p, indent=2))
    except Exception as e:
        print("No se resolvió proc:", e)

    # resolvemos servicio
    try:
        print("\nResolviendo svc://local/httpd ...")
        s = resolve("svc://local/httpd")
        print(json.dumps(s, indent=2))
    except Exception as e:
        print("No se resolvió svc:", e)
