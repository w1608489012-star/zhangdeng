# Windows 可见窗口截图清单

以下 JPEG 均由真实桌面窗口截图接口保存；不是 offscreen/QML 合成图。截图只显示合成实验数据。尺寸为截图画布尺寸（含系统窗口框），客户区实测尺寸见同目录 `display-environment.txt`。

| 截图 | 截图尺寸 | SHA-256 | 说明 |
|---|---:|---|---|
| `home-900x650.jpg` | 902×682 | `6c74abd4ad0b84839d88a5cee410b1b0159b80b994dbb144b675ba6ff5b313dc` | 实际窗口过程截图 |
| `search-duplicate-900x650.jpg` | 902×682 | `704529b9b40fac5f97b8f93c391435ff0e1fa1bc2c0393485bba6a5d0ee9c445` | 实际窗口过程截图 |
| `900-draft-unsaved.jpg` | 902×682 | `3b1f64c50c3850c01532b1c0ab7c0387a90ac8fe67746dc422f223e4e2c99584` | 实际窗口过程截图 |
| `900-switch-blocked-plan-unresolved.jpg` | 902×682 | `73f90e5ddddc63f479e79198df5ee391d8117a435d1a637bbcb01cafb1b1a05b` | 实际窗口过程截图 |
| `900-plan-cancelled.jpg` | 902×682 | `98fa412246c4a9f1b061d1aaeb4f2a66a5bf0fc3bde44f129ca3bc83ff1830ce` | 修复前：已取消计划仍显示未解决警告 |
| `900-postfix-cancel-status.jpg` | 902×682 | `20dcf9fc3644e9c15b9d2d829824e13c3c7a5208dfdb00cd0533243bc7983cc3` | 修复后：取消核验状态更新且草稿仍保留 |
| `900-final-plan-cancelled.jpg` | 902×682 | `d0cd689e991702fb0de0c3a0ab8d3bbbafdece0be8d0293e3c917a13ac294a5c` | 最终源码可见复核 |
| `900-final-history-detail.jpg` | 902×682 | `be00a101c6245cf41b7238a05da76565c89a30cf68e9aefe831d3ddf48eb1ebb` | 最终源码可见复核 |
| `900-final-search-restored.jpg` | 902×682 | `9e87906d4937ee02efc4b5dec7abccb787b791f773045d5a32a21821c4c88b71` | 最终源码可见复核 |
| `1366-home.jpg` | 1368×799 | `5dfb3ee143218e4a4d179d9394864eb24dd80292d11d8716556dc8e5ca945487` | 实际窗口过程截图 |
| `1366-search-duplicate.jpg` | 1368×799 | `a981d26cf1fa08d15bcbc9a60d6eb60ab4e80e7f090cdd9aef8c241e2b3509eb` | 实际窗口过程截图 |
| `1366-selected-plan-workspace.jpg` | 1368×799 | `853fde0e0abc3c1c5bf67409f1da9b240a34b452c91576928c86d3f164bf5fbe` | 实际窗口过程截图 |
| `1366-plan-preview.jpg` | 1368×799 | `dadd4962b04bcf5a14b1f04da5b862e863f50e563c0cd7d7629c923dee45abd0` | 实际窗口过程截图 |
| `1366-final-plan-cancelled.jpg` | 1368×799 | `c2c76e843edc0885485340b5e5451bca7fd8aa65baa62d1e170bffdb03bb26e6` | 最终源码可见复核 |
| `1366-final-history-detail.jpg` | 1368×799 | `edf5c167fcf32047fca86a800b09caf0f0d5f18702bce31dd300380e8f713ed7` | 最终源码可见复核 |
| `1366-final-search-restored.jpg` | 1368×799 | `4e5563e3b585b20190f9e9167bd17f678f37b7a9ad753b8df7413b7f270c468b` | 最终源码可见复核 |

如需重新核对某个原始图像，可按表中 SHA-256 校验。

