# Unity / 游戏形态

同时区分玩家运行时、Editor 工具链、资源导入和构建管线；场景目录不是运行时所有权模型。

## 参与者与真实入口

- 参与者：玩家、设计师、程序、构建系统、后端服务、平台 SDK。
- 真实入口：MonoBehaviour 生命周期、输入/事件、EditorWindow/MenuItem、AssetPostprocessor、构建回调、网络消息和存档加载。

## 候选切片

- 输入到游戏状态、渲染/音频反馈和存档的主要玩法链路。
- Editor 操作到 Asset/Scene/Prefab 变更、Undo、刷新和持久化。
- 域重载、进程崩溃、断网或存档损坏后的恢复链路。

## 状态、所有权与外部边界

- 区分 Scene/Prefab/ScriptableObject 序列化状态、运行时内存、Editor 偏好、缓存和服务端权威状态。
- 记录 Unity 主线程、域重载、对象生命周期、资源引用和写盘时点。
- 外部边界包括包、原生插件、平台 SDK、设备输入、后端和版本控制。

## 启动部署与风险匹配验证

- 记录 Unity/Package 版本、打开场景、Batchmode、构建目标、Addressables/资源管线和发布流程。
- EditMode/PlayMode 测试不能替代真实 Editor 交互、构建播放器或设备验证。
- 对会写 Scene/Prefab/Asset 的工具，验证 Undo、重复执行、域重载和异常中断后的权威状态。

## 常见误判

- 把 Library/Temp 生成物当源码，或因脚本可编译就声称编辑器流程可用。
- 忽略 Editor 与 Runtime 是不同生命周期和权限边界。
- 把 Console 无错误当成视觉、输入、存档或恢复验收。

