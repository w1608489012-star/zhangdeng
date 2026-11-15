using System;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Collections.Generic;

namespace ZhangdengArchLab;

// This is a MEMORY-ONLY state model. No real filesystem operations.
public sealed class DemoState
{
    private readonly JsonDocument _fixture;
    private readonly List<string> _results = new();
    private readonly List<(string OldName, string NewName)> _plan = new();
    private bool _confirmed;
    private string _previewBinding = "";
    private string _previewPrefix = "";
    public string Saved { get; private set; }
    public string Draft { get; private set; }
    public int Version { get; private set; } = 1;
    public bool Dirty => Draft != Saved;
    public string Status { get; private set; } = "准备就绪：全部操作仅为内存模拟。";
    public string Result { get; private set; } = "";
    public string Query { get; private set; } = "";
    public string Theme { get; private set; } = "light";
    public string Density { get; private set; } = "standard";

    private DemoState(JsonDocument fixture)
    {
        _fixture = fixture;
        Saved = fixture.RootElement.GetProperty("workspace").GetProperty("name").GetString() ?? "演示工作空间";
        Draft = Saved;
    }
    public static DemoState Load(string path) => new(JsonDocument.Parse(File.ReadAllText(path)));

    public void Edit(string value)
    {
        Draft = value;
        Status = Dirty ? "存在未保存草稿。" : "草稿与已保存版本一致。";
    }
    public void Save()
    {
        if (string.IsNullOrWhiteSpace(Draft)) { Status = "名称不能为空，未保存。"; return; }
        var normalized = Draft.Trim();
        // Formatting-only edits must not fabricate a persisted revision.
        if (normalized != Saved) Version++;
        Saved = normalized; Draft = Saved;
        Status = $"已保存版本 v{Version}（仅内存）。";
    }
    public void PreviewWorkspace()
    {
        Result = $"预览已保存版本 v{Version}：{Saved}｜目标：浏览器、文档目录" +
                 (Dirty ? "；注意：未保存修改不在本次预览内" : "") + "。不执行。";
    }
    public void Search(string query)
    {
        Query = query;
        _results.Clear(); _plan.Clear(); _confirmed = false; _previewBinding = "";
        if (!string.IsNullOrWhiteSpace(query))
            foreach (var f in _fixture.RootElement.GetProperty("files").EnumerateArray())
            {
                var name = f.GetProperty("name").GetString() ?? "";
                if (name.Contains(query.Trim(), StringComparison.Ordinal)) _results.Add(name);
            }
        Status = _results.Count == 0 ? "无匹配；不会生成重命名计划。" : $"找到 {_results.Count} 个合成结果。";
        Result = _results.Count == 0 ? "无匹配" : string.Join("、", _results);
    }
    // V06 lab-only preview gate: conservative across the entire synthetic fixture.
    // Not a production path/permission checker or filesystem race defense.
    private static readonly HashSet<string> Reserved = BuildReserved();
    private static HashSet<string> BuildReserved()
    {
        var names = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "CON", "PRN", "AUX", "NUL" };
        for (int i = 1; i <= 9; i++) { names.Add($"COM{i}"); names.Add($"LPT{i}"); }
        return names;
    }
    private static bool InvalidCharacter(char ch) => ch < 32 || "<>:\"/\\|?*".Contains(ch);
    private static bool SafeComponent(string name) =>
        !string.IsNullOrEmpty(name) && name.Length <= 200 &&
        !name.EndsWith(' ') && !name.EndsWith('.') &&
        !name.Any(InvalidCharacter) && !Reserved.Contains(name.Split('.')[0]);

    private bool ValidPreview(string prefix)
    {
        if (string.IsNullOrWhiteSpace(prefix) || prefix.Length > 40 || prefix.Any(InvalidCharacter))
            return false;
        var occupied = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var f in _fixture.RootElement.GetProperty("files").EnumerateArray())
            occupied.Add(f.GetProperty("name").GetString() ?? "");
        var sources = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var targets = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var name in _results)
        {
            var target = prefix + name;
            if (!SafeComponent(name) || !SafeComponent(target) ||
                string.Equals(name, target, StringComparison.OrdinalIgnoreCase) ||
                !sources.Add(name) || !targets.Add(target) || occupied.Contains(target))
                return false;
        }
        return true;
    }
    private string CurrentPreviewBinding() => JsonSerializer.Serialize(new {
        sources = _results.ToArray(),
        plan = _plan.Select(p => new[] { p.OldName, p.NewName }).ToArray(),
        occupied = _fixture.RootElement.GetProperty("files").EnumerateArray()
            .Select(f => f.GetProperty("name").GetString() ?? "").ToArray()
    });
    public void PreviewRename(string? customPrefix = null)
    {
        _plan.Clear(); _confirmed = false; _previewBinding = "";
        if (_results.Count == 0) { Status = "未选择任何结果，无法预览。"; return; }
        var prefix = customPrefix ?? _fixture.RootElement.GetProperty("rename_prefix").GetString() ?? "归档_";
        if (!ValidPreview(prefix))
        {
            Status = "重命名预览已拒绝：名称不安全或目标冲突；未写入文件。";
            Result = "";
            return;
        }
        foreach (var name in _results) _plan.Add((name, prefix + name));
        _previewBinding = CurrentPreviewBinding();
        _previewPrefix = prefix;
        Status = $"仅预览 {_plan.Count} 条重命名计划；未写入文件。";
        Result = string.Join("\n", _plan.Select(p => p.OldName + " → " + p.NewName));
    }
    public void ConfirmRename()
    {
        if (_plan.Count == 0) { Status = "没有有效预览，禁止模拟确认。"; return; }
        if (_confirmed) { Status = "该模拟计划已经确认过，拒绝重复提交。"; return; }
        if (string.IsNullOrEmpty(_previewBinding) ||
            _previewBinding != CurrentPreviewBinding() || !ValidPreview(_previewPrefix))
        {
            _plan.Clear(); _previewBinding = ""; Result = "";
            Status = "预览已失效：文件列表或计划发生变化，请重新预览。";
            return;
        }
        _confirmed = true;
        Status = "已记录一次模拟确认；未执行任何真实文件操作。";
    }
    public void CancelDemo()
    {
        var c = _fixture.RootElement.GetProperty("cancel_case");
        Result = Status = $"停止后续项目（演示）：{c.GetProperty("succeeded").GetInt32()} 成功、{c.GetProperty("unknown").GetInt32()} 未知、{c.GetProperty("not_attempted").GetInt32()} 未执行。未知项禁止自动重试。";
    }
    public void SetTheme(string v) { if (v == "light" || v == "dark") { Theme = v; Status = "主题演示设置已调整（仅内存）。"; } }
    public void SetDensity(string v) { if (v == "standard" || v == "compact") { Density = v; Status = "密度演示设置已调整（仅内存）。"; } }
    public object Snapshot() => new {
        saved = Saved, draft = Draft, dirty = Dirty, version = Version,
        query = Query, results = _results.ToArray(),
        plan = _plan.Select(p => new[] { p.OldName, p.NewName }).ToArray(),
        confirmed = _confirmed, theme = Theme, density = Density,
        status = Status, result = Result
    };
    public void ResetSettings()
    {
        Theme = _fixture.RootElement.GetProperty("settings").GetProperty("theme").GetString() ?? "light";
        Density = _fixture.RootElement.GetProperty("settings").GetProperty("density").GetString() ?? "standard";
        Status = "界面偏好已恢复演示默认（仅内存），未触及业务数据。";
    }
}
