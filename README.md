# PropGraph 十题实验

使用 Linux 或 WSL2（建议 Ubuntu 24.04，克隆到 Linux 主目录），准备 Python 3.12、venv、Git 和能运行 Linux 容器的 Docker。Windows 原生 PowerShell 不适用。旧版 pg10 镜像需要重建。

## 在仓库根目录用 Bash 执行

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
docker build -t pg10:original - < Dockerfile
python run.py GRAPH --plan
```

带 --plan 仅展示计划，不需要密钥，不构建环境，不调用模型。正式运行需支持 OpenAI 兼容流式对话、原生工具调用及 tool_choice=required 的网关。使用获准接收题面和源码的服务，地址填到 /v1。模型名按网关填写，不加 openai/ 前缀。

```bash
export DS_BASE_URL='https://你的网关/v1'
export DS_MODEL='deepseek-v4.1-flash'
read -rsp 'API Key ' DS_API_KEY; echo
export DS_API_KEY
```

以下命令会产生费用，按需选一行执行。每组默认串行执行 10 题共 65 轮，每轮上限 200 次请求、5400 秒。四组共 260 轮。

```bash
python run.py CUR
python run.py HIST
python run.py GRAPH
python run.py E
```

单题示例为 `python run.py HIST --tasks ZNC --tag first`。这是完整题族。新标签独立计费，默认全量不会跳过已用其他标签跑过的题。相同标签和组不覆盖，不自动续跑。若某轮异常，原入口可能继续同题后续轮，启动器在题族结束后检查退出状态和空评分，遇异常暂停后续题族。缺失评分请核对 eval/eval.log。

| 组 | 输入与工具 |
|---|---|
| CUR | 仅本轮题面，仓库保留历轮提交 |
| HIST | 历史普通题面及本轮题面 |
| GRAPH | HIST 加原版 v4.1 控制器、ioi 工具和跨轮状态 |
| E | HIST 加当前轮 explicit 补充说明，R1 无补充，不启用控制器 |

计划在 chains/local/experiments/，结果在 runs/标签-组/题号-组/R编号/。查看 execution.json、evaluation.json、trajectory.json 和 submission.patch。不要提交运行目录或凭据。

## 与原实验的对应关系

- runner.py 来自 codex-chain-lab/main20/ioi/graph_experiment/runner.py，只为 E 增加显式说明并沿用 HIST 策略。workspace.py 同源。模型工具循环使用仓库内 mini-swe-agent 2.4.6 和 agy-chain-lab/method-v4.1/agent_controller。预算依据 stage_and_run_main45_planB_ds.py。流式传输来自 agy-chain-lab/scripts/template。
- benchmark_runtime.py 使用十题随附的种子、评分脚本和模板的 XML 评分逻辑。原服务器的专用沙箱改为本机 Docker，容器断网，按命令启动，同轮共享 /app 与 /tmp。主机上的模型客户端需要联网。运行时不要把工作目录挂到额外的容器路径。
- 本地缺少服务器实测时冻结的完整环境，依赖版本和工具链可能不同。E 属于扩展条件。不能宣称与旧 45 题完全等价。原版 AST 调用图仅解析 Python，十题中只有 ZMC、ZNC 是 Python，其他语言不具备相同 AST 覆盖。
