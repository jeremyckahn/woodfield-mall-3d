#!/usr/bin/env python3
"""Assemble the self-contained Woodfield viewer HTML."""
import base64, os

S = "/home/jeremyckahn/.hermes/cache/scratch/woodfield/"
OUT = "/home/jeremyckahn/woodfield-mall/woodfield_viewer.html"

tpl = open(S + "viewer_template.html", encoding="utf-8").read()
three = open(S + "three.min.js", encoding="utf-8").read()
orbit = open(S + "OrbitControls.js", encoding="utf-8").read()
gltf = open(S + "GLTFLoader.js", encoding="utf-8").read()
glb = base64.b64encode(open("/home/jeremyckahn/woodfield-mall/woodfield.glb", "rb").read()).decode()

for name, src in [("three", three), ("orbit", orbit), ("gltf", gltf)]:
    if "</script" in src.lower():
        raise SystemExit(f"{name} contains </script — needs escaping")

html = (tpl.replace("__THREE_JS__", three)
           .replace("__ORBIT_JS__", orbit)
           .replace("__GLTF_JS__", gltf)
           .replace("__GLB_B64__", glb))
open(OUT, "w", encoding="utf-8").write(html)
print("wrote", OUT, os.path.getsize(OUT) // 1024, "KB")