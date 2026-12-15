# Retired deployment scripts

Kept for reference only. **Do not run these against the current box.**

| Script | What it did | Replaced by |
|---|---|---|
| `deploy_to_ec2.ps1` | Copied `backend/` to an older EC2 instance over `scp` from a Windows laptop. No config check, no backup, no service restart, and a hard-coded host that no longer exists | [`../deploy-from-github.sh`](../deploy-from-github.sh) |
| `launch_vllm.sh` | Started vLLM by hand with an earlier Phi-3.5-vision SARChat model | [`../sarchat-vllm.t4.service`](../sarchat-vllm.t4.service) (InternVL2.5-2B, fp16 for the T4) |

They were moved here from the repository root on 2026-12-15 to keep the root to entry points only. Git history has their earlier location.
