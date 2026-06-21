# 集成电路综合实验

本仓库整理了《集成电路原理与设计》课程实验的 Verilog 仿真工程和 LaTeX 实验报告。

## 内容

- `verilog/`：二阶 RC 低通滤波器 RTL、输入激励模块、testbench、Icarus Verilog 仿真脚本、VVP/VCD 文件和验证日志。
- `report/`：LaTeX 实验报告源码、报告 PDF、波形图片、报告中引用的源码和验证脚本。

## 运行仿真

在 `verilog/` 目录下运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\run_sim.ps1
```

如需运行 python-control 的独立验证：

```powershell
powershell -ExecutionPolicy Bypass -File .\run_matlab_verify.ps1
```

## 说明

实验实现了 100 MHz 时钟下、时间常数为 10 us 的二阶 RC 低通滤波器，并用三路输入激励、VCD 波形、独立浮点模型和 `control.matlab` 接口进行了结果比对。

本项目由 Codex 完成。
