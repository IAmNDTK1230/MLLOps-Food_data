"""Private, small reproducibility transport. No raw reviews, canonical DB or credentials."""

import json
import tarfile

from experiments.scripts.common import CAMPAIGN, ROOT, sha, write


def main():
    files = [
        "src/experiments/absa/metrics.py",
        "experiments/scripts/common.py",
        "experiments/scripts/qwen_weak_campaign.py",
        "experiments/datasets/private/sql_weak_v2/train.jsonl",
        "experiments/datasets/private/sql_weak_v2/validation.jsonl",
        "experiments/datasets/manifests/sql_weak_v2.json",
        "experiments/manifests/qwen_upstream_sources.json",
    ]
    archive = ROOT / "experiments/datasets/private/colab_sql_weak_input.tar.gz"
    with tarfile.open(archive, "w:gz") as tf:
        for name in files:
            tf.add(ROOT / name, arcname=name, recursive=False)
    write(
        ROOT / "experiments/manifests/colab_transport.json",
        {
            "path": str(archive.relative_to(ROOT)),
            "sha256": sha(archive),
            "bytes": archive.stat().st_size,
            "files": {n: sha(ROOT / n) for n in files},
            "excluded": [
                "TEST questions/answers",
                "canonical SQLite/CSV",
                "customer reviews",
                "W&B credentials",
                "HF credentials",
                "production checkpoints",
            ],
            "privacy": "Upload only in your private authorized Colab session; no public Drive link; delete session upload after collecting adapters.",
        },
    )
    cells = []

    def markdown(text):
        cells.append({"cell_type": "markdown", "metadata": {}, "source": text.splitlines(True)})

    def code(text):
        cells.append(
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": text.splitlines(True),
            }
        )

    markdown(
        "# Foody private QLoRA reproduction\nNOT EXECUTED in Colab. Local experiment is the authoritative executed result. Request an authorized free GPU; no billing changes. Private upload contains only weak synthetic SQL TRAIN/DEV and source code. Never upload `.env` files or canonical databases. TEST remains local.\n"
    )
    code(
        '%pip install "transformers==5.20.2" "peft==0.22.0" "bitsandbytes==0.50.2" "accelerate==1.15.0" "numpy==2.4.1" safetensors\n'
    )
    code(
        "from google.colab import files\nfrom pathlib import Path\nimport os,tarfile,hashlib,json,torch\nos.environ['WANDB_MODE']='offline'\nassert torch.cuda.is_available(), 'Select an authorized GPU runtime first'\nprint(torch.__version__, torch.cuda.get_device_name(0), torch.cuda.mem_get_info())\nuploaded=files.upload()\nassert set(uploaded)=={'colab_sql_weak_input.tar.gz'}\npayload=uploaded['colab_sql_weak_input.tar.gz']\nassert hashlib.sha256(payload).hexdigest()=='"
        + sha(archive)
        + "'\nwith tarfile.open(fileobj=__import__('io').BytesIO(payload),mode='r:gz') as tf:\n    for entry in tf.getmembers():\n        assert not entry.name.startswith('/') and '..' not in Path(entry.name).parts and entry.isfile()\n    tf.extractall('.',filter='data')\ndel uploaded,payload\n"
    )
    code(
        "from huggingface_hub import snapshot_download\nfrom experiments.scripts.common import ROOT,write,sha\nsources=json.loads((ROOT/'experiments/manifests/qwen_upstream_sources.json').read_text())\nsource=next(r for r in sources if r['model'].endswith('Instruct'))\nsnapshot=Path(snapshot_download(source['model'],revision=source['revision'],allow_patterns=['*.json','*.safetensors','*.txt','*.model','LICENSE','merges.txt'],token=False))\nfor meta in source['expected_weight_files']:\n    assert sha(snapshot/meta['file'])==meta['sha256']\nsource['snapshot']=str(snapshot);source['download_status']='COMPLETED'\n"
    )
    code(
        "from transformers import AutoTokenizer\nfrom peft import prepare_model_for_kbit_training\nfrom experiments.scripts.qwen_weak_campaign import cases,pack,train_adapter\nfrom transformers import AutoModelForCausalLM,BitsAndBytesConfig\ntrain=cases('train','sql_weak_v2');dev=cases('validation','sql_weak_v2')\ntok=AutoTokenizer.from_pretrained(snapshot);tok.pad_token=tok.eos_token\nlimit=next(n for n in [256,384,512] if n>=max(len(pack(tok,r)[0]) for r in train+dev))\ndata_manifest=json.loads((ROOT/'experiments/datasets/manifests/sql_weak_v2.json').read_text())\nprotocol={'dataset':data_manifest['dataset'],'supervision':data_manifest['supervision'],'splits':data_manifest['splits'],'source_csv_sha256':data_manifest['source_csv_sha256'],'source_revision':source['revision'],'execution_host':'USER_EXECUTED_COLAB_NOT_LOCAL_CAMPAIGN','max_sequence_length':limit}\nquant=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=torch.float16)\nbase=AutoModelForCausalLM.from_pretrained(snapshot,quantization_config=quant,dtype=torch.float16,device_map={'':0},attn_implementation='sdpa')\nbase=prepare_model_for_kbit_training(base,use_gradient_checkpointing=True,gradient_checkpointing_kwargs={'use_reentrant':False})\n# Fixed reproducibility configuration; no test selection. For a new sweep use DEV only.\nconfig={'phase':'colab_reproduction','rank':8,'alpha':16,'dropout':.05,'learning_rate':2e-4,'micro_batch_size':1,'gradient_accumulation':8,'effective_batch_size':8,'epochs':2,'seed':42,'sequence_length':limit,'max_grad_norm':1.,'warmup_ratio':.1,'loss_mask':'assistant only'}\nbase,result=train_adapter(base,tok,train,dev,config,protocol,source,limit)\nprint({k:result[k] for k in ['run_id','best_validation_loss','adapter_sha256','adapter_bytes','trainable_parameters']})\n"
    )
    code(
        "import tarfile\noutput=Path('foody_colab_adapter.tar.gz')\nwith tarfile.open(output,'w:gz') as tf:\n    parent=(ROOT/result['adapter']).parent\n    for p in parent.rglob('*'):\n        if p.is_file() and p.name in ['adapter_model.safetensors','adapter_config.json','adapter_manifest.json']:\n            tf.add(p,arcname=str(p.relative_to(parent)))\nfiles.download(str(output))\n# Import using import_colab_adapter.py, then local SQLite evaluation. No remote TEST tuning.\n"
    )
    selection = ROOT / f"experiments/manifests/{CAMPAIGN}_qwen_selection_v2.json"
    if selection.exists():
        cfg = {
            **json.loads(selection.read_text(encoding="utf-8"))["selected"],
            "phase": "colab_reproduction",
            "epochs": 2,
        }
        for cell in cells:
            if cell["cell_type"] == "code":
                text = "".join(cell["source"])
                text = "\n".join(
                    "config=" + repr(cfg) + ";config['sequence_length']=limit"
                    if line.startswith("config={'phase':")
                    else line
                    for line in text.split("\n")
                )
                cell["source"] = text.splitlines(True)
    write(
        ROOT / "experiments/notebooks/QWEN_PRIVATE_QLORA_COLAB.ipynb",
        {
            "cells": cells,
            "metadata": {
                "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                "language_info": {"name": "python"},
            },
            "nbformat": 4,
            "nbformat_minor": 5,
        },
    )
    print(
        json.dumps({"transport_bytes": archive.stat().st_size, "colab_execution": "NOT_EXECUTED"})
    )


if __name__ == "__main__":
    main()
