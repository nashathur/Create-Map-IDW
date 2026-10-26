---
title: Peta IDW BMKG
emoji: 🌧
colorFrom: indigo
colorTo: blue
sdk: gradio
sdk_version: 6.30.0
python_version: "3.12"
app_file: app.py
pinned: false
---

# Peta IDW · Stasiun Klimatologi Papua Barat

Web page for the Create-Map-IDW package: upload the data files, check the maps
detected from them, pick the wilayah, run and download the maps.

Hardware: ZeroGPU (the only Gradio hardware a free account can host; the app
runs on CPU and never takes a GPU, so it uses no GPU quota).

Secrets (Space settings → Variables and secrets): `GEMINI_API_KEY`, `GITHUB_TOKEN`.

Source of these files: `space/` in https://github.com/nashathur/Create-Map-IDW;
design in `docs/hf-space-plan.md` there.
