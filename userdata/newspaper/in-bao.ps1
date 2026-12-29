# In một tờ báo ra khổ A4 dọc, vừa khít vùng in được của máy in, không méo hình.
# App gọi script này trong Share > Actions (xem README.md cùng thư mục).
#   powershell -NoProfile -ExecutionPolicy Bypass -File in-bao.ps1 <ảnh> <tên máy in> [-RaTep <tệp>]
# -RaTep: in thử ra tệp, không ra giấy.
param(
    [Parameter(Mandatory)][string]$Anh,
    [Parameter(Mandatory)][string]$MayIn,
    [string]$RaTep
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$tai = New-Object System.Drawing.Printing.PrintDocument
$tai.PrinterSettings.PrinterName = $MayIn
if (-not $tai.PrinterSettings.IsValid) { throw "Khong co may in '$MayIn'" }
$a4 = $tai.PrinterSettings.PaperSizes | Where-Object { $_.Kind -eq 'A4' } | Select-Object -First 1
if (-not $a4) { throw "May in '$MayIn' khong co kho A4" }

$tai.DocumentName = 'Bao xua ' + [IO.Path]::GetFileName($Anh)
$tai.DefaultPageSettings.PaperSize = $a4
$tai.DefaultPageSettings.Landscape = $false
$tai.DefaultPageSettings.Color = $true
$tai.PrintController = New-Object System.Drawing.Printing.StandardPrintController   # không hiện hộp thoại
if ($RaTep) {
    $tai.PrinterSettings.PrintToFile = $true
    $tai.PrinterSettings.PrintFileName = [IO.Path]::GetFullPath($RaTep)
}

$hinh = [System.Drawing.Image]::FromFile([IO.Path]::GetFullPath($Anh))
try {
    $tai.add_PrintPage({
        param($nguon, $trang)
        $vung = $trang.PageSettings.PrintableArea      # gốc tọa độ nằm ở góc vùng in được
        $ti = [Math]::Min($vung.Width / $hinh.Width, $vung.Height / $hinh.Height)
        $rong = $hinh.Width * $ti
        $cao = $hinh.Height * $ti
        $trang.Graphics.InterpolationMode = 'HighQualityBicubic'
        $trang.Graphics.DrawImage($hinh, [single](($vung.Width - $rong) / 2), [single](($vung.Height - $cao) / 2), [single]$rong, [single]$cao)
        $trang.HasMorePages = $false
    })
    $tai.Print()
} finally {
    $hinh.Dispose()
    $tai.Dispose()
}
