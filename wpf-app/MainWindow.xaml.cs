using System.Diagnostics;
using System.Windows;
using System.Windows.Navigation;

namespace GenRankShiftGuard;

public partial class MainWindow : Window
{
    private readonly MainWindowViewModel _viewModel;

    public MainWindow()
    {
        InitializeComponent();
        // UI-thread marshaller for the background producer-consumer pipeline.
        _viewModel = new MainWindowViewModel(action => Dispatcher.Invoke(action));
        DataContext = _viewModel;
        Loaded += async (_, _) => await _viewModel.LoadAsync();
    }

    private void Hyperlink_RequestNavigate(object sender, RequestNavigateEventArgs e)
    {
        try
        {
            Process.Start(new ProcessStartInfo(e.Uri.AbsoluteUri) { UseShellExecute = true });
        }
        catch
        {
            // 브라우저 실행 실패는 무시합니다.
        }
        e.Handled = true;
    }
}
