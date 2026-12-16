# PropGraph 十题试跑

包含 NAT1、NAT4、NAT5、NAT8、NAT9、ZGTS、ZICV、ZMC、ZNC、ZRBN，覆盖 C、C++、Go、Python 和 JavaScript。

## 公司电脑启动

准备 Python 3.12、Git 和 Docker（Linux 容器）。在仓库根目录打开 PowerShell。把网关地址和模型名换成实际值，程序会自动追加 /chat/completions。仅使用获准接收题面和代码的服务。

```powershell
Get-Content Dockerfile | docker build -t pg10 -
$env:DS_BASE_URL='https://你的网关/v1'
$env:DS_MODEL='实际模型名'
$env:DS_API_KEY=[System.Net.NetworkCredential]::new('',(Read-Host 'API Key' -AsSecureString)).Password
python run.py HIST --tasks ZNC
```

最后一行开始调用付费 API。确认单题结果后再跑全量。

```powershell
python run.py HIST
python run.py GRAPH
python run.py E
```

默认每轮最多 100 步。结果放在 runs/pilot/ 下，按模式和题族区分，已完成轮次会跳过。更换模型或实验设置时用 --tag 新名称分开保存。不要提交密钥和运行日志。

入口为适配独立电脑新写的脚本，GRAPH 调用原项目的 IOIController。尚未做端到端验证，和原 45 题合并统计前需核对运行设置及评分口径。
