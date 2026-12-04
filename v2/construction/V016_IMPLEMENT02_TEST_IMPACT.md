# V0.16 IMPLEMENT02 自动化测试影响清单

本轮没有修改正式测试源码、`test_scopes.json`、`approved_nodes.json`、Pin 或 runner。没有运行 EE01。以下为只读引用检索结果，是待授权回归范围，不是通过结果。

- 修改的正式 QML 文件：15。
- 因文件名或稳定 objectName 引用而命中的测试文件：33。
- `test_scopes.json` 中包含这些测试文件的范围：22。
- 静态 objectName 检查：移除 0 项；新增 5 项。
- `fileSearchActionGrid` 及原 900/1366 列数表达式均保留。

## QML 文件修改

- `v2/app/qml/pages/AppsPage.qml`
- `v2/app/qml/pages/AutomationPage.qml`
- `v2/app/qml/pages/ClipboardPage.qml`
- `v2/app/qml/pages/CoordinationPage.qml`
- `v2/app/qml/pages/DeviceHealthPanel.qml`
- `v2/app/qml/pages/DeviceLivePanel.qml`
- `v2/app/qml/pages/DeviceSelfCheckPanel.qml`
- `v2/app/qml/pages/DeviceTrendsPanel.qml`
- `v2/app/qml/pages/FavoritesPage.qml`
- `v2/app/qml/pages/FilesPage.qml`
- `v2/app/qml/pages/PersonalKnowledgePage.qml`
- `v2/app/qml/pages/PersonalSkillsPage.qml`
- `v2/app/qml/pages/QuickControlPage.qml`
- `v2/app/qml/pages/SkillsCatalogPage.qml`
- `v2/app/qml/pages/WindowSwitchPage.qml`

## 命中的批准测试范围

- `app_security`：`v2/app/tests/test_app_core01.py`, `v2/app/tests/test_app_core02.py`, `v2/app/tests/test_app_core03.py`, `v2/app/tests/test_app_core_closure01.py`
- `final_batch01`：`v2/app/tests/test_final_batch01.py`
- `function_closure01`：`v2/app/tests/test_function_closure01.py`
- `function_closure04`：`v2/app/tests/test_function_closure04.py`
- `function_closure05`：`v2/app/tests/test_function_closure05.py`
- `gui_closure01`：`v2/app/tests/test_gui_closure01.py`
- `gui_closure02`：`v2/app/tests/test_app_core01.py`, `v2/app/tests/test_device_core02_qml.py`, `v2/app/tests/test_file_search_qml.py`, `v2/app/tests/test_gui_closure02.py`, `v2/app/tests/test_window_switch_qml.py`
- `gui_closure03`：`v2/app/tests/test_gui_closure03.py`
- `gui_closure04`：`v2/app/tests/test_gui_closure04.py`
- `knowledge`：`v2/app/tests/test_personal_knowledge_lab.py`
- `product_realuse06`：`v2/app/tests/test_product_realuse06.py`
- `product_realuse07`：`v2/app/tests/test_product_realuse07.py`
- `product_realuse08`：`v2/app/tests/test_product_realuse08.py`
- `product_realuse09`：`v2/app/tests/test_product_realuse09.py`
- `product_realuse10`：`v2/app/tests/test_product_realuse10.py`
- `product_realuse11`：`v2/app/tests/test_product_realuse11.py`
- `product_realuse13`：`v2/app/tests/test_product_realuse13.py`
- `product_realuse14`：`v2/app/tests/test_product_realuse14.py`
- `skill_core01`：`v2/app/tests/test_skill_core01.py`
- `skill_core02`：`v2/app/tests/test_skill_core02.py`
- `skill_visible_fix01`：`v2/app/tests/test_skill_visible_fix01.py`
- `v2_full`：`v2/app/tests/test_app_core01.py`, `v2/app/tests/test_app_core02.py`, `v2/app/tests/test_app_core03.py`, `v2/app/tests/test_app_core_closure01.py`, `v2/app/tests/test_device_core01_qml.py`, `v2/app/tests/test_device_core02_qml.py`, `v2/app/tests/test_device_core04.py`, `v2/app/tests/test_file_rename_preview.py`, `v2/app/tests/test_file_search_qml.py`, `v2/app/tests/test_file_task_history_qml.py`, `v2/app/tests/test_knowledge_core02_qml_contract.py`, `v2/app/tests/test_personal_knowledge_lab.py`, `v2/app/tests/test_qml_smoke.py`, `v2/app/tests/test_window_switch_qml.py`

## 被引用测试文件

- `v2/app/tests/test_app_core01.py`: objectName `appRegisterPreviewButton`, `appsPage`
- `v2/app/tests/test_app_core02.py`: objectName `appLaunchConfirmationDialog`, `appLaunchHistoryCard`, `appLaunchPrepareButton`, `appsPage`
- `v2/app/tests/test_app_core03.py`: objectName `appExecutionConfirmationDialog`, `appExecutionConfirmationSummary`, `appExecutionLabCard`, `appExecutionPrepareButton`, `appExecutionTargetLabel`, `appLaunchPreviewCard`, `appsPage`
- `v2/app/tests/test_app_core_closure01.py`: objectName `appExecutionConfirmButton`, `appExecutionConfirmationDialog`, `appExecutionConfirmationSummary`, `appsPage`
- `v2/app/tests/test_device_core01_qml.py`: objectName `deviceMetricGrid`, `deviceMetricValue_`, `deviceMonitorCard`, `devicePauseButton`, `deviceProfileCard`, `deviceSafetyNotice`, `deviceSampleCount`, `deviceStartButton`
- `v2/app/tests/test_device_core02_qml.py`: objectName `confirmDeviceHealthReport`, `deviceCpuTrendChart`, `deviceFrequencyTrendChart`, `deviceFrequencyUnavailableCard`, `deviceHealthConfirmAcceptButton`, `deviceHealthConfirmCancelButton`, `deviceHealthConfirmQuestionButton_`, `deviceHealthConfirmQuestionDialog`, `deviceHealthContinueNoteSaveButton`, `deviceHealthContinueNoteText`, `deviceHealthDetailCard`, `deviceHealthNoteKind`, `deviceHealthResolveAcceptButton`, `deviceHealthResolveCaseButton`, `deviceHealthResolveCaseDialog`, `deviceHealthVerticalScrollBar`, `deviceHistoryCleanupConfirmation`, `deviceHistoryCleanupConfirmationSummary`, `deviceHistoryRefreshButton`, `deviceIntervalLabel` …
- `v2/app/tests/test_device_core04.py`: objectName `cancelLocalDeviceDiagnostics`, `confirmDeviceHealthReport`, `previewDeviceHealthReport`, `previewDiagnosticPackage`, `runLocalDeviceDiagnostics`；文件名引用 `DeviceSelfCheckPanel.qml`
- `v2/app/tests/test_file_rename_preview.py`；文件名引用 `FilesPage.qml`
- `v2/app/tests/test_file_search_qml.py`: objectName `fileRenameActionFlow`, `fileRenameCancelButton`, `fileRenameGenerateButton`, `fileRenamePreviewHistory`, `fileRenamePreviewItems`, `fileRenamePreviewStatus`, `fileRenamePreviewSummary`, `fileRenameReplacementValue`, `fileRenameRuleGrid`, `fileRenameRuleSelector`, `fileRenameRuleValue`, `fileRenameSelection_`, `fileSearchActionGrid`, `fileSearchButton`, `fileSearchCancelButton`, `fileSearchDirectorySelector`, `fileSearchExtensionInput`, `fileSearchKeywordInput`, `fileSearchNextPage`, `fileSearchPreviousPage` …；文件名引用 `FilesPage.qml`
- `v2/app/tests/test_file_task_history_qml.py`: objectName `fileSearchScrollView`, `fileTaskHistoryClearSelectionButton`, `fileTaskHistoryDetail`, `fileTaskHistoryDetailCounts`, `fileTaskHistoryDetailNotice`, `fileTaskHistoryEntries`, `fileTaskHistoryEntry_`, `fileTaskHistoryRefreshButton`；文件名引用 `FilesPage.qml`
- `v2/app/tests/test_final_batch01.py`；文件名引用 `CoordinationPage.qml`, `SkillsCatalogPage.qml`
- `v2/app/tests/test_function_closure01.py`: objectName `automationLabRuleDescription`, `automationLabRuleName`, `automationRuleConfirm`, `automationRuleConfirmDialog`, `automationRulePreviewSummary`, `automationSaveRuleDisabled`, `automationStartNewRule`
- `v2/app/tests/test_function_closure04.py`: objectName `automationConfirmManualRun`, `automationLocalRunHistory`, `automationManualTrigger`
- `v2/app/tests/test_function_closure05.py`: objectName `automationCenterPage`, `automationLabNotice`, `automationOnceScheduleDateTime`, `automationOnceScheduleStatus`；文件名引用 `AutomationPage.qml`
- `v2/app/tests/test_gui_closure01.py`: objectName `deviceSampleCount`
- `v2/app/tests/test_gui_closure02.py`: objectName `appCatalogDetailsCard`, `appExecutionActionFlow`, `appExecutionState`, `appGrantState`, `appLaunchActionFlow`, `appLaunchPreviewCard`, `appRegistrationState`, `fileRenameActionFlow`, `fileRenameCancelButton`, `fileRenameGenerateButton`, `fileRenameRuleGrid`, `fileSearchActionGrid`, `fileSearchCancelButton`, `fileSearchNextPage`, `fileSearchPageLabel`, `fileSearchPreviousPage`, `prepareWindowSwitchPreview`, `runtimeWorkspace_`, `syntheticWindowList`, `windowLabActionFlow`；文件名引用 `AppsPage.qml`, `DeviceHealthPanel.qml`, `DeviceLivePanel.qml`, `DeviceSelfCheckPanel.qml`, `DeviceTrendsPanel.qml`, `FilesPage.qml`, `WindowSwitchPage.qml`
- `v2/app/tests/test_gui_closure03.py`: objectName `cancelSkillInvocation`, `confirmKnowledgeOperation`, `confirmSkillInvocation`, `discardKnowledgeDraftDialog`, `flashNotesTab`, `knowledgeBodyScroll`, `knowledgeConfirmationDialog`, `knowledgeEditorPanel`, `knowledgeIndexAuthorizationDialog`, `knowledgeListPanel`, `knowledgeListScroll`, `knowledgeModeTabs`, `knowledgeSavePreviewBody`, `knowledgeSearchInput`, `personalKnowledgePage`, `personalSkillCardList`, `personalSkillEditorDialog`, `skillEditorTargetOrder`, `skillEditorWorkspaceBindings`, `skillInvocationConfirmation` …；文件名引用 `PersonalKnowledgePage.qml`, `PersonalSkillsPage.qml`
- `v2/app/tests/test_gui_closure04.py`: objectName `addScenarioTarget`, `automationCenterPage`, `automationDeclineWorkspaceConfirmation`, `automationPageScroll`, `automationPlanDisabled`, `automationPlanUnavailable`, `automationRuleDraftStatus`, `automationRuleName`, `automationRulesUnavailable`, `automationRunActivityDetails`, `cancelAutomationRuleDraft`, `cancelScenarioDraft`, `clearClipboardDisplay`, `clipboardPageScroll`, `clipboardTextContent`, `confirmAddFavorite`, `coordinationEvidenceStatus`, `coordinationInsightsPage`, `coordinationPageScroll`, `favoriteRouteChoice` …；文件名引用 `AutomationPage.qml`
- `v2/app/tests/test_knowledge_core02_qml_contract.py`；文件名引用 `PersonalKnowledgePage.qml`
- `v2/app/tests/test_personal_knowledge_lab.py`: objectName `personalKnowledgePage`；文件名引用 `PersonalKnowledgePage.qml`
- `v2/app/tests/test_product_realuse06.py`: objectName `fileDirectoryPicker`, `fileDirectoryRegisterButton`, `fileOrganizationSuggestion_`, `fileRenameGenerateButton`, `fileRenameRuleGrid`, `fileSearchMaximumSizeInput`, `fileSearchMinimumSizeInput`, `fileSearchModifiedAfterInput`, `fileSearchModifiedBeforeInput`, `fileSearchPermissionButton`, `fileSearchScrollView`, `filesPage`；文件名引用 `FilesPage.qml`
- `v2/app/tests/test_product_realuse07.py`: objectName `clipboardTextContent`, `clipboardTextPage`, `importClipboardToPrivateNote`, `knowledgeIndexDirectoryChoice`, `knowledgeIndexSourceOpenDialog`, `knowledgeModeTabs`, `knowledgeRegisterDirectoryHint`, `personalKnowledgePage`, `readClipboardOnce`；文件名引用 `PersonalKnowledgePage.qml`
- `v2/app/tests/test_product_realuse08.py`: objectName `addSkillWorkflowStep`, `newPersonalSkill`, `personalSkillCardList`, `personalSkillCategory`, `personalSkillSearch`, `personalSkillSort`, `personalSkillWorkspaceBindingChoice`, `personalSkillsPage`, `skillTemplateKind`, `skillWorkspaceBinding`, `structuredWorkflowEditorNotice`
- `v2/app/tests/test_product_realuse09.py`: objectName `deviceTrendEventLimitNotice`, `deviceTrendSampleLimitNotice`；文件名引用 `DeviceLivePanel.qml`, `DeviceSelfCheckPanel.qml`, `DeviceTrendsPanel.qml`, `WindowSwitchPage.qml`
- `v2/app/tests/test_product_realuse10.py`: objectName `appCatalogCandidateCard`, `appCatalogSafetyNotice`, `appRegisteredTargetSelect_`, `appRegisteredTargets`, `appRegisteredTargetsCard`, `applyClearClipboard`, `cancelClearClipboard`, `clipboardTextContent`, `confirmAddFavorite`, `confirmClearClipboard`, `copyClipboardPreview`, `favoritesPage`, `favoritesSessionNotice`, `openAddFavoriteDialog`, `openFavorite_`, `quickControlDoNotDisturb`, `quickControlPauseSuggestions`, `quickControlRefreshCoordination`, `readClipboardOnce`
- `v2/app/tests/test_product_realuse11.py`: objectName `automationRuleCategory`, `automationRuleSearch`, `automationRulesRepeater`, `automationScheduleKind`, `automationScheduleLocalTime`, `automationScheduleWeekdays`, `automationTriggerType`；文件名引用 `AutomationPage.qml`
- `v2/app/tests/test_product_realuse13.py`: objectName `automationWorkflowBinding`；文件名引用 `AutomationPage.qml`
- `v2/app/tests/test_product_realuse14.py`: objectName `addScenarioCondition`, `coordinationInsightsPage`, `coordinationPageScroll`, `coordinationQueueSection`, `coordinationQueueStatus`, `coordinationRefresh`, `coordinationRefreshQueue`, `coordinationRefreshTaskHistory`, `coordinationTaskApprovalSummary`, `coordinationTaskHistorySection`, `coordinationTaskHistoryStatus`, `coordinationTaskHistoryStatusFilter`, `coordinationTaskHistoryTypeFilter`, `saveScenarioCard`, `scenarioDraftName`, `scenarioFivePartExplanation_`, `scenarioTargetPreview`, `scenarioTargetPreviewCancel`, `scenarioTargetPreviewConfirm`, `scenarioTargetPreview_` …；文件名引用 `CoordinationPage.qml`
- `v2/app/tests/test_qml_smoke.py`: objectName `authorizeKnowledgeIndexBody`, `authorizeKnowledgeSearchDirectory`, `buildKnowledgeIndex`, `cancelKnowledgeIndexAuthorization`, `confirmKnowledgeIndexAuthorization`, `deviceSelfCheckPanel`, `filesPage`, `knowledgeIndexAuthorizationDialog`, `knowledgeIndexEmptyState`, `knowledgeIndexQuery`, `knowledgeIndexRecursiveScope`, `knowledgeModeTabs`, `openRunningWindows`, `personalKnowledgePage`, `previewDeviceHealthReport`, `refreshSyntheticWindows`, `runLocalDeviceDiagnostics`, `runningWindowsPage`, `windowLabSafetyNotice`
- `v2/app/tests/test_skill_core01.py`: objectName `addSkillTarget`, `cancelSkillInvocation`, `confirmDeleteSkill`, `confirmSkillInvocation`, `deletePersonalSkill`, `deleteSkillConfirmation`, `editPersonalSkill`, `moveSkillTargetDown`, `newPersonalSkill`, `personalSkillsPage`, `previewPersonalSkill`, `savePersonalSkill`, `skillCardDelegate`, `skillEditorDescription`, `skillEditorName`, `skillEditorTargetOrder`, `skillInvocationConfirmation`, `skillOutputName`, `skillSelectedName`, `skillTargetChoice` …；文件名引用 `PersonalSkillsPage.qml`
- `v2/app/tests/test_skill_core02.py`: objectName `addSkillWorkspace`, `cancelSkillInvocation`, `confirmSkillInvocation`, `editPersonalSkill`, `newPersonalSkill`, `previewPersonalSkill`, `savePersonalSkill`, `skillApprovalPrompt`, `skillEditorDescription`, `skillEditorName`, `skillInvocationConfirmation`, `skillOutputName`, `skillTemplateKind`, `skillWorkspaceChoice`, `togglePersonalSkill`, `workflowWorkspaceChoice`；文件名引用 `PersonalSkillsPage.qml`
- `v2/app/tests/test_skill_visible_fix01.py`: objectName `deletePersonalSkill`, `editPersonalSkill`, `personalSkillCardList`, `personalSkillEditorDialog`, `previewPersonalSkill`, `savePersonalSkill`, `skillApprovalPrompt`, `skillCardBackground`, `skillCardDelegate`, `skillCardDetailsPanel`, `skillCardLabel`, `skillInvocationConfirmation`, `skillOutputName`, `skillSelectedName`, `workflowWorkspaceChoice`；文件名引用 `PersonalSkillsPage.qml`
- `v2/app/tests/test_window_switch_qml.py`: objectName `cancelWindowSwitchConfirmation`, `confirmSyntheticWindowSwitch`, `openRunningWindows`, `prepareWindowSwitchPreview`, `refreshSyntheticWindows`, `runningWindowsPage`, `runningWindowsScrollView`, `windowSwitchConfirmationDialog`

## 结论与门禁

- 正式 QML 布局变更需要在源码封板并获准后对相关范围执行 EE01 复验；本阶段只做 QML 诊断、隔离完整 QML 启动/页面路由抓取及截图索引核对。
- 本阶段未对任何按钮发送事件，没有调用应用启动、保存业务配置、清空剪贴板、启动自动化/工作流/设备监测或打开文件。
- OFFSCREEN 字体引擎没有返回字体族；当前 PNG 不能验证中文可读性、对比度、无障碍朗读、真实鼠标键盘、DPI 或 Win32 文件关联。
