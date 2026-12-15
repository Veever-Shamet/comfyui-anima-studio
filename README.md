# Anima Studio Nodes for ComfyUI

[Anima Studio 2.2.1](https://github.com/ertyased/comfyui-anima-studio/tree/27f0b7d) をもとに、ComfyUI のキャンバス上で生成できるようにしたフォークです。ComfyUI 0.49.0 で動作を確認しています。

## 使い方

1. `ComfyUI/custom_nodes` で `git clone https://github.com/Veever-Shamet/comfyui-anima-studio.git` を実行します。元の Studio と同じノード ID を使うので、同時に有効にするのは片方だけにしてください。
2. ComfyUI を再起動し、[Anima-Studio.json](Anima-Studio.json) をキャンバスにドロップします。ノード検索では `Anima Studio` と入力してください。
3. **Anima Studio Loader → Anima Studio Generate → Preview Image** の順につながっています。プロンプトを編集し、実行してください。保存する場合は Generate の `IMAGE` を **Save Image** に接続します。

| ノード | 用途 |
| --- | --- |
| Anima Studio Loader | Anima のモデル、テキストエンコーダ、VAE を読み込みます。各出力は標準のノードでも使えます。 |
| Anima Studio Generate | テキストから生成し、`IMAGE` と `LATENT` を出力します。`image` に画像をつなぐと再描画、`mask` もつなぐと白い部分だけ再描画します。 |
| Anima Studio Prompt | テンプレートを展開し、正負のプロンプトを `STRING` で出力します。標準の CLIP Text Encode と組み合わせて使えます。 |
| Anima Studio Regions | マスクごとに文章を指定します。出力の `model` と `positive` を Generate の `model` と `positive_override` に接続します。 |
| Anima Studio Detailer / Detailer Spots | マスクで指定した領域を高解像度で描き直すか、処理対象を色付きで確認します。 |
| Anima Studio Tagger | WD タガーで画像からタグを抽出します。この機能のみ WD モデルと `onnxruntime` が必要です。 |

**モデル選択**　`(auto)` は下表のファイルをサブフォルダも含めて探します。ファイル名の大文字と小文字、ハイフン、アンダースコア、空白、ピリオドの違いは無視します。別のモデルを使うときはプルダウンで明示的に選択します。ノードはモデルをダウンロードしません。

| ComfyUI のモデルフォルダ | 自動選択の優先順 |
| --- | --- |
| `models/diffusion_models` | `anima-aesthetic-v1.1.safetensors` → `anima-base-v1.0.safetensors` |
| `models/text_encoders` または `models/clip` | `qwen_3_06b_base.safetensors` |
| `models/vae` | `qwen_image_vae.safetensors` → `wan_2.1_vae.safetensors` |

**再描画と拡大**　画像は指定サイズに合わせて中央で切り抜きます。元の構図を保つ場合は縦横比を合わせ、`denoise` を小さくします。マスクは元画像と同じ縦横比にします。マスク外の画素を保つ合成は `IMAGE` 出力に適用されます。画像入力がない場合の denoise は 1.0 です。

**LoRA と ControlNet**　LoRA は Loader と Generate の間に標準の Load LoRA を挟みます。ControlNet の出力は `positive_override` と `negative_override` につなぎます。接続した側のテキスト欄は使われません。

## テンプレート

Generate と Prompt の両方で使えます。例えば `a {animal} in a {red|blue} scarf, {>weather}` と入力し、`lists` に次の内容を貼り付けます。

```text
[animal]
fox
cat
[weather]
morning mist
evening sun
```

- `{animal}` と `{red|blue}` はシードに従って選択します。`{{animal|weather}}` はリスト名を選んでからその中の項目を選びます。空行と `#` で始まる行は無視します。
- `{>weather}` は `list_index` の行を使い、最後まで進むと先頭に戻ります。0 が先頭です。実行ごとに順送りにするには、行番号の生成後の動作を `increment` に変更します。
- `lists` は元の Studio の `anima-studio-lists.json` の内容も受け取れます。リストはワークフローに保存されます。共有する際は内容を確認してください。
- 元のページの固定シードでの選択手順を使います。ブラウザの履歴やページのランダム選択の履歴は参照しません。

## English quick start

Clone this fork into `ComfyUI/custom_nodes`, restart ComfyUI and drag [Anima-Studio.json](Anima-Studio.json) into the editor. Install only one copy of Studio. Use **Anima Studio Loader → Anima Studio Generate → Preview Image**. Attach an image for a tiled redraw, or an image and mask to repaint white areas. Use the standard LoRA loader between Loader and Generate. **Anima Studio Prompt** also works independently with any text encoder. No additional packages are needed for generation.

## Optional Studio page / 旧ページ

専用ページ、ギャラリー、LoRA ライブラリの管理機能、プレビューの変更は初期状態で無効です。利用する場合だけ環境変数 `ANIMA_STUDIO_WEB=1` を設定して ComfyUI を起動します。ファイルの変更や削除を行うルートも有効になるため、外部に公開しないでください。

Set `ANIMA_STUDIO_WEB=1` **before starting ComfyUI** to enable the original page and its file management routes. Keep it local. The following notes apply only to this optional mode. For WD tagging, install `onnxruntime` with ComfyUI's Python.

### Original Studio page

A control page for [ComfyUI](https://github.com/comfyanonymous/ComfyUI) built for the Anima
models: prompts with lists and templates, a LoRA library, a detailer, inpaint, upscale and
more, on one page at `http://127.0.0.1:8188/anima-studio`. It queues graphs through the
ComfyUI API, so no ComfyUI tab has to be open.

Languages: English and Russian ([README по-русски](README.ru.md)). A language is added with one
file, see [docs/development.md](docs/development.md).

Open `/anima-studio`. If the Anima files are not there yet, the page says so and offers to
download them: the model, the text encoder and the VAE from the
[official repository](https://huggingface.co/circlestone-labs/Anima), about 5.6 GB together,
into the folders of ComfyUI. The same list is under **Settings → Components**.

## Pages

The bar on the left has sections; a name unfolds its pages.

- **Generation**: prompt, size, seed, model, Turbo, presets, ControlNet, a grid of variants of
  one setting. The detailer and upscale can run after every picture, and *Repeat* keeps
  generating.
  A picture is shown while it is drawn, refreshed every so many steps (10 by default, set in
  Settings), with a button that stops this one and lets the queue go on. The status tells how long
  each took.
  **Characters**: a card made on the Characters tab is put into the prompt, a box or the reference
  in one press.
  **Regional Prompter**: draw boxes and write what is in each; the detailer and the upscale that
  run after it keep to the boxes too. **Character reference**: draws the
  character of a picture, or two of two, in a new scene, by one of three node packs of your choice.
- **Canvas**: one picture worked on in steps. Redraw what is painted (the mask can also be
  chosen by words), a rectangle or the whole picture, draw from a colour sketch (over a picture
  or on a white sheet), extend the frame, redraw faces and hands. Every step gives variants to
  choose from, with history and a before/after curtain. One variant or all of them can go to the gallery. Variants and steps are temporary files
  of ComfyUI and are gone after its restart: *Save* puts the picture into the gallery.
- **img2img**: a new picture over a ready one.
- **Detailer**: finds faces, hands or anything named and redraws each place in a large size.
- **Inpaint**: redraws what is painted over; a colour sketch can be painted and redrawn. The redraw size can
  be chosen, and the model can be shown the whole picture (on the canvas too).
- **Upscale**: enlarges a picture and redraws its details in tiled VAE passes.
- **Describe**: a prompt from a picture: booru tags or sentences.
- **From file**: reads the prompt and settings from a picture made by this page, ComfyUI,
  A1111/Forge, NovelAI, InvokeAI, SwarmUI or Fooocus.
- **Lists**: lists for prompt templates, and the check of a list.
- **Characters**: cards with the tags, LoRAs and picture of a character. The check of a list makes one of a
  line and its picture in one press.
- **Library** and **Compare**: your LoRAs with cards, downloads from Civitai, order, and
  comparing LoRAs by weights and prompts.
- **Settings**: language, blur of previews for adults, the live preview while drawing, the sound, the Civitai key, the files of
  the loaders, your own tags, the components, and switches for the pages and blocks you do not use.

The edges of the columns can be dragged; a double press gives the width back. Several tabs of
the studio share the settings. Ctrl+Enter starts the open page, Ctrl+V pastes a copied picture wherever one is chosen.

## What each feature needs

Only ComfyUI and the Anima files are required. A page or block that misses something says so.

The model files below, except the VACE weights and the describer, can be downloaded under
**Settings → Components**; node packs are installed in ComfyUI Manager.

| Feature | Needs |
| --- | --- |
| Sharper preview while drawing (off by default, makes generation slower) | `lighttaew2_1.safetensors` from [lightx2v/Autoencoders](https://huggingface.co/lightx2v/Autoencoders) in `models/vae_approx`. ComfyUI shows this preview dark and striped; the studio corrects it, for every such preview of ComfyUI |
| ControlNet | ComfyUI-Anima-LLLite nodes and Anima LLLite weights |
| Regional Prompter: rectangles with a text each, drawn inside them | nothing |
| Character reference | [ComfyUI-Anima-Ref-Adapter](https://github.com/ElectronGirl/ComfyUI-Anima-Ref-Adapter) nodes and `anima_ref_adapter_v2_r64.safetensors` from [ElectronGirl/anima-ref-adapter](https://huggingface.co/ElectronGirl/anima-ref-adapter) in `models/loras` (the weights are non-commercial) |
| Character reference by SnapRef, chosen in the block | [SnapRef](https://github.com/ArcAnima/SnapRef) nodes and `snapref_v3.safetensors` from [0ppxnhximxr/snapref-v3](https://huggingface.co/0ppxnhximxr/snapref-v3) in `models/loras` (the weights are non-commercial) |
| Character reference by Role Ref, chosen in the block, one character | the files of the [comfyui folder of Anima-Role-Ref-KV](https://huggingface.co/AnticPan/Anima-Role-Ref-KV/tree/main/comfyui) in `custom_nodes/anima-role-ref-kv` and `anima-role-ref-kv-v2.0.safetensors` from the same repository in `models/loras` (the weights are non-commercial) |
| Canvas: mask by words and redrawing of faces and hands | the SAM3 file of the detailer |
| Canvas: a sketch followed by its lines | an Anima LLLite ControlNet and the LLLite nodes |
| VACE ControlNet (experimental) | ComfyUI-Advanced-ControlNet with Anima VACE support (PineCookie's `fix/anima-vace-hardening` branch) and VACE weights, such as `TaihoC/Anima-ControlNet-VACE-Depth` or `khanghy1000/Anima-ControlNet-VACE-Canny` (the Canny weights are non-commercial) |
| Depth maps | Depth Anything 3 in `models/geometry_estimation` |
| Detailer | `sam3.1_multiplex_fp16.safetensors` from `Comfy-Org/sam3.1` in `models/checkpoints` |
| Guided inpaint | `anima-lllite-inpainting-v2.safetensors` from `kohya-ss/Anima-LLLite` and the LLLite nodes |
| Upscale model (optional) | any model in `models/upscale_models` |
| Booru tags and tag completion | `onnxruntime` and a WD tagger folder in `models/taggers` with `model.onnx` and `selected_tags.csv`, such as `SmilingWolf/wd-eva02-large-tagger-v3` |
| Descriptions in sentences | a Qwen3-VL text encoder |

Your own tags for completion are typed in the settings or loaded from a `.txt` or `.csv` file; they need no tagger.

## LoRAs

LoRAs are listed by the studio itself from the folders ComfyUI knows. Titles, trigger words,
strengths and previews are read from `name.metadata.json` and the picture beside each file, as
Lora Manager writes them. A LoRA with no base model written there takes it from its folder
(`Anima`, `Illustrious`, `Pony`). Lora Manager is not needed; if it stays installed, change a
LoRA in one of the two, not in both.

The library shows the folders as a tree. New ones are made under it, a card dragged onto a
folder moves there with its files, and an empty folder can be deleted.

A card shows what is known of a LoRA and changes it, and gives the examples from Civitai and
the studio's own pictures made with it. You can download by links (the versions are chosen,
every file is checked against its SHA256), fetch details by hash, find newer versions and
duplicates. Deleted LoRAs wait in `_anima_trash` and can be brought back. Nothing is asked of
Civitai until a button is pressed. The Civitai key is kept in `anima-studio-civitai.json` in
the ComfyUI user folder and is sent to Civitai only.

## Prompt templates

`{list name}` in a prompt becomes a random line of that list, `{red|blue}` one of the variants
written in place, `{{naruto|bleach}}` a line of one of those lists. Lines starting with `#` are
not picked. With a fixed seed the picks follow it, so a picture can be made again; with a random seed a choice
between fewer than ten is dealt like cards, so that none comes again before the rest had its turn. The starter lists
(characters of grown-ups only, artists, styles and so on) take their tags from
[Laxhar/noob-wiki](https://huggingface.co/datasets/Laxhar/noob-wiki) (Apache-2.0).

`{>list name}` takes the lines in order instead: each generation the next one, after the last the first again. To run
prompts from a file, load a `.txt` with one prompt a line on the **Lists** tab, press **Insert in order** and set the
number of runs. Under the prompt you see which line comes next and can change it. Only the Generation tab moves a list
on: reworking a picture does not use a line up.

## Where things are kept

| What | Where |
| --- | --- |
| Finished pictures, with their settings inside | `output/AnimaStudio*.png` |
| Deleted pictures | `output/_anima_trash` |
| Pictures given to the page | `input/anima-studio` |
| Presets, lists, favorites | `anima-studio-*.json` in the ComfyUI user folder |
| The rest of what the page remembers | the browser's local storage |

## Safety

The studio adds routes to ComfyUI that read and write files (deleting pictures and LoRAs,
downloading models). ComfyUI has no login. **Do not open ComfyUI to the network or the
internet** unless it is behind something that does: anyone who can reach it can use these
routes.

## Licence

The code is under [GPL-3.0](LICENSE). The Anima models have their own, non-commercial licence;
read it in their repository before using the pictures commercially.
