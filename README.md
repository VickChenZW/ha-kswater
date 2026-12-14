# 昆山水费 Home Assistant 集成

查询微信营业厅已绑定的昆山水费户号。每个户号的设备页显示余额、欠费、最近账单用水量、最近账单金额和历史账单笔数。历史账单实体的 `bills` 属性包含最近 366 天查询范围内的明细，每条保留抄表日、用水量、应收和实收金额。账单周期可能跨月，传感器按服务端账单展示。

## 安装

- HACS 中添加自定义仓库 `https://github.com/VickChenZW/ha-kswater`，类别选 **集成**。下载并重启 Home Assistant。
- 手动安装时，把本仓库的 `custom_components/kswater` 目录复制到 Home Assistant 配置目录的 `custom_components/` 下，再重启。

## 配置

1. 在自己的微信昆山水费营业厅打开账单，用 Reqable 找到发往 `wxgl.kswater.com` 的 `GetUserBindedWaterNumbers` 或 `GetUserHistoryBills` 请求。
2. 从请求头复制 `user-wxopenid` 的值。它可用于读取自己的水费信息，应保存在自己的 HA 配置中。
3. 在 HA 打开 **设置 → 设备与服务 → 添加集成 → 昆山水费**，填入该值。集成会读取已绑定户号，每 6 小时刷新。

已登录会话的同一 OpenID 可重复读取。服务端拒绝该身份时，可在 HA 的重新认证流程中重新填写。当前接口未观察到独立的 Token 刷新流程。增减绑定户号后，重新加载集成可更新设备列表。
