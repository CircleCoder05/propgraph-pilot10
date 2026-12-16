# 实验交接

按 README.md 在 Linux 或 WSL2 仓库根目录运行。四组统一用 run.py，先用 --plan 查看范围。未获实验授权时不要发 API 请求或回放题目。不要输出密钥。
保持普通题面、控制器、预算、工具协议和评分器不变。禁止向解题模型暴露参考补丁、grader 或其他组输出。只有 E 可追加本轮 explicit。
检查每轮 execution.json 的 outcome.exit_status 和 evaluation.json 的 obligations。空结果或异常退出需单独报告。重新运行用新 --tag 和明确的 --tasks，避免重复计费。
