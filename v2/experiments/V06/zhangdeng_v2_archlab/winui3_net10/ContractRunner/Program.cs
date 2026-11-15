// Pure .NET deterministic contract runner. No WinUI dependency, no host file mutations.
using System;using System.IO;using System.Linq;using System.Collections.Generic;using System.Text.Json;
using ZhangdengArchLab;
var root=AppContext.BaseDirectory;
using var doc=JsonDocument.Parse(File.ReadAllText(Path.Combine(root,"contract_cases.json")));
var cases=doc.RootElement.GetProperty("cases");
var output=new List<object>();
foreach(var c in cases.EnumerateArray()){
    var id=c.GetProperty("id").GetString()!;
    var m=DemoState.Load(Path.Combine(root,"fixture.json"));
    foreach(var step in c.GetProperty("steps").EnumerateArray()){
        var op=step.GetProperty("op").GetString();
        var v=step.TryGetProperty("value",out var val)?val.GetString()??"":"";
        switch(op){
            case "edit":m.Edit(v);break;case "save":m.Save();break;
            case "preview_workspace":m.PreviewWorkspace();break;case "search":m.Search(v);break;
            case "preview_rename":m.PreviewRename(step.TryGetProperty("value", out _) ? v : null);break;case "confirm_rename":m.ConfirmRename();break;
            case "cancel":m.CancelDemo();break;case "set_theme":m.SetTheme(v);break;
            case "set_density":m.SetDensity(v);break;case "reset_settings":m.ResetSettings();break;
            default:throw new Exception("Unknown operation "+op);
        }
    }
    var snapshot=JsonSerializer.SerializeToElement(m.Snapshot());
    foreach(var kv in c.GetProperty("expect").EnumerateObject()){
        var k=kv.Name;var v=kv.Value;
        if(k.EndsWith("_contains")){
            var actual=snapshot.GetProperty(k[..^9]).GetString()??"";
            if(!actual.Contains(v.GetString()??"",StringComparison.Ordinal))throw new Exception($"{id}: {k} mismatch");
        }else if(k.EndsWith("_length")){
            var actual=snapshot.GetProperty(k[..^7]).GetArrayLength();
            if(actual!=v.GetInt32())throw new Exception($"{id}: {k} mismatch");
        }else if(!JsonElement.DeepEquals(snapshot.GetProperty(k),v)){
            throw new Exception($"{id}: {k} expected={v.GetRawText()} actual={snapshot.GetProperty(k).GetRawText()}");
        }
    }
    output.Add(new{id,snapshot});
}
Console.WriteLine(JsonSerializer.Serialize(output,new JsonSerializerOptions{WriteIndented=true}));
Console.Error.WriteLine($"C# CONTRACT: {output.Count}/{cases.GetArrayLength()} PASS");
