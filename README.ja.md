# ContinuityDirector — v0.1.0 Early Preview

AI動画の生成と延長を繰り返すと、元動画・派生候補・生成設定・採用区間の関係が分かりにくくなります。ContinuityDirectorは、ComfyUIを使う映像制作者が境界フレームを比較し、採否と制作履歴を残すためのツールです。Windowsのオフライン合成デモから、モデルなしで試せます。生成済みの動画を登録し、親区間に複数の候補を関連付けて、CLIと静的HTMLで確認できます。

[English](README.md)

![合成親動画とComfyUI標準ノードの候補を表示したHTML](docs/review.png)

## クイックスタート · 合成動画デモ

Windows 11 x64とPython 3.12を用意し、ソースのルートでPowerShellを開きます。

```powershell
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install .
& $python examples\demo.py demo-output
Start-Process .\demo-output\review\index.html
```

図形だけで作ったWebMの区間3本から、同じ親区間に対する採用・却下の例が作られます。動画、各候補の開始・終了フレーム、親の終了フレーム、承認状態、生成設定を確認できます。承認操作はCLIで行います。レポートを移動するときは `review` フォルダ全体を移してください。動画のコピーと入力した設定が含まれるため、共有前に内容を確認してください。

レビューとサンプル実行にGPU、ComfyUI、APIキー、モデルは不要です。依存の導入時はPyPI等から固定バージョンのパッケージを取得します。ブラウザでの再生にはWebMまたは対応コーデックのMP4を使用してください。保存容量は元素材の複製、抽出画像、HTML出力ごとの媒体コピーに応じて増えます。

## 自分の動画をレビューする

同じPowerShellで、入力パスを自分の動画に置き換えて実行します。

```powershell
$project = ".\my-review"
& $python -m director --project-dir $project create film "My film" courtyard "Courtyard"
$parent = & $python -m director --project-dir $project asset video .\parent.mp4 | ConvertFrom-Json
$take = & $python -m director --project-dir $project asset video .\take.mp4 | ConvertFrom-Json
& $python -m director --project-dir $project inspect courtyard parent $parent
& $python -m director --project-dir $project inspect courtyard take-a $take --parent parent
& $python -m director --project-dir $project compare courtyard --parent parent
& $python -m director --project-dir $project approve take-a "Reviewer" --note "境界を確認"
& $python -m director --project-dir $project approved --output .\approved.json
& $python -m director --project-dir $project export .\history.json
& $python -m director --project-dir $project report .\review
```

- `inspect --settings settings.json` で、別ツールで使用したモデル、ワークフローの版、seed等をUTF-8のJSONオブジェクトとして記録できます。
- 重複部分のある候補では、`--start 3/20` で動画の提示時刻0.15秒を使用区間の開始にします。指定時刻以降の最初の実フレームと、その直前のフレームを確認できます。プレビューは元素材全体を再生します。
- 候補は未承認から始まります。`reject` で却下、`unreview` で未承認へ戻せます。最新の判断が現在状態になり、過去の判断は履歴JSONに残ります。フレーム単体の承認は `approve-frame` です。
- 失敗した `inspect` は同じ引数で再試行できます。条件を変えた候補は新しいIDで登録します。JSONとHTMLの出力先には新しい名前を指定してください。

ComfyUIへの送信・回収は下記の手順で試せます。GPUモデルでの実生成は未検証です。 [コードの出所](docs/PROVENANCE.md)
## ComfyUI連携（Phase 2）

**導入済みの場合**は、既存ComfyUIをループバックで起動し、ワークフローをAPI形式で保存します。投入は通常の生成キューを使い、成果物はComfyUIの通常の出力先に保存されます。承認済み終了フレームを使う場合は、固有名のPNGがComfyUIの入力先に追加されます。

**未導入の場合**は、[公式Windows Portable](https://docs.comfy.org/installation/comfyui_portable_windows) を別途導入します。付属のAPIサンプルは標準の EmptyImage、SaveWEBM、SaveImage を使うため、モデルとカスタムノードは不要です。

1. venv導入後、PowerShellで `. .\examples\comfy-loopback.ps1` を実行し、必要ならサーバーURLを変更します。
2. `& $python -m director @comfy comfy-check` で疎通を確認します。
3. 英語READMEの実行例に従い、親動画を登録します。`comfy-preview` のハッシュを確認し、元JSONを読んでから `comfy-submit --expect-hash` で投入します。
4. `comfy-status` が `complete` になったら `comfy-collect` で成果物を回収します。`comfy-candidate` で動画を候補にし、通常の `report` と `approve` を使います。
5. 次ジョブで終了フレームを使う場合は、別のラベルで `--parent take-a --end-from --load-node 1` を指定します。付属の `examples/comfy-next.json` は終了フレームをPNGとして保存するサンプルです。

切断後は同じラベルですぐ再投入せず、状態照会と成果物回収をやり直します。サーバー側が履歴を失った場合や古い版が別のIDを発行して照合できない場合は、ComfyUI側のキュー・履歴を確認してから別のラベルで操作してください。

履歴の自動記録は元ワークフローのハッシュ、指定された数値設定、prompt ID、アップロードした入力素材ID、回収した素材IDに限定します。画像の付随情報や動画コンテナのタグは回収時に除去します。素材に映り込む情報、音声、手入力したラベルやメモは共有前に確認してください。信頼できるワークフローを指定してください。

検証環境は Windows x64 build 26300.10251、Python 3.12.10／3.12.11、ComfyUI v0.46.0（コミット a277b5b）です。サーバー再起動で履歴を失った場合や、接続・動画プレビューの問題は [復旧手順](docs/recovery.md) を参照してください。手入力の設定・ラベル・メモは共有前に確認してください。

実APIで標準CPUノードの成果物回収を確認しました。ComfyUIサーバーの検証には既存venvの依存を読み取り利用しています。第三者の別PCとGPUによる実AI動画生成は未検証で、特定モデルの動作保証はありません。[Apache License, Version 2.0](LICENSE) の下で配布します。 [著作権表示](COPYRIGHT) · [第三者表記](THIRD_PARTY_NOTICES.md)
