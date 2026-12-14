---
title: SLA 怎么算
type: 规则
roles: [全部]
applies_to: 风险分流 PRD v0.17
status: 待上线（随风险分流需求生效）
source: SLA 配置 · 风险分流 PRD v0.17 · F-04
owner: 待填写
updated: 2026-12-12
check: 已对照 PRD
---

# SLA 怎么算

- 每个告警等级有一个预期解决时限，在 SLA 配置里查看
- 从事件的首次告警开始计时，到结案时停止
- 超过时限仍未结案，会触发 SLA 超时告警并持续提醒，直到结案
