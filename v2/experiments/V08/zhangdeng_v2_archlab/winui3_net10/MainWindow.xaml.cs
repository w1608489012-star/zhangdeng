using System;
using System.IO;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;

namespace ZhangdengArchLab;

public sealed partial class MainWindow : Window
{
    private DemoState? _model;
    public MainWindow()
    {
        InitializeComponent();
        _model = DemoState.Load(Path.Combine(AppContext.BaseDirectory, "fixture.json"));
        DraftBox.Text = _model.Draft;
        Refresh();
    }
    private void Refresh()
    {
        if (_model == null) return;
        StatusText.Text = _model.Status;
        ResultText.Text = _model.Result;
        SavedText.Text = $"已保存版本 v{_model.Version}：{_model.Saved}";
        DirtyText.Text = _model.Dirty ? "存在未保存草稿" : "草稿与已保存版一致";
    }
    private void OnNavigationChanged(NavigationView sender, NavigationViewSelectionChangedEventArgs args)
    {
        var page = (args.SelectedItem as NavigationViewItem)?.Tag?.ToString() ?? "home";
        if (HomePage is null) return;
        HomePage.Visibility = page == "home" ? Visibility.Visible : Visibility.Collapsed;
        WorkspacePage.Visibility = page == "workspace" ? Visibility.Visible : Visibility.Collapsed;
        FilesPage.Visibility = page == "files" ? Visibility.Visible : Visibility.Collapsed;
        SettingsPage.Visibility = page == "settings" ? Visibility.Visible : Visibility.Collapsed;
    }
    private void OnDraftChanged(object sender, TextChangedEventArgs e) { if (_model == null) return; _model.Edit(DraftBox.Text); Refresh(); }
    private void OnSaveWorkspace(object sender, RoutedEventArgs e) { _model?.Save(); Refresh(); }
    private void OnPreviewWorkspace(object sender, RoutedEventArgs e) { _model?.PreviewWorkspace(); Refresh(); }
    private void OnSearch(object sender, RoutedEventArgs e) { _model?.Search(FileQuery.Text); Refresh(); }
    private void OnPreviewRename(object sender, RoutedEventArgs e) { _model?.PreviewRename(); Refresh(); }
    private void OnConfirmRename(object sender, RoutedEventArgs e) { _model?.ConfirmRename(); Refresh(); }
    private void OnCancel(object sender, RoutedEventArgs e) { _model?.CancelDemo(); Refresh(); }
    private void OnLight(object sender, RoutedEventArgs e) { _model?.SetTheme("light"); Root.RequestedTheme = ElementTheme.Light; Refresh(); }
    private void OnDark(object sender, RoutedEventArgs e) { _model?.SetTheme("dark"); Root.RequestedTheme = ElementTheme.Dark; Refresh(); }
    private void OnStandard(object sender, RoutedEventArgs e) { _model?.SetDensity("standard"); Refresh(); }
    private void OnCompact(object sender, RoutedEventArgs e) { _model?.SetDensity("compact"); Refresh(); }
    private void OnReset(object sender, RoutedEventArgs e) { _model?.ResetSettings(); Root.RequestedTheme = ElementTheme.Light; Refresh(); }
}
