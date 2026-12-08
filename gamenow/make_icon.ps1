param(
    [Parameter(Mandatory = $true)][string]$Src,
    [Parameter(Mandatory = $true)][string]$Dst
)

# Converts an .exe (its icon), .jpg or .png into a 512x512 transparent PNG.
Add-Type -AssemblyName System.Drawing
try {
    if ([System.IO.Path]::GetExtension($Src).ToLowerInvariant() -eq '.exe') {
        $img = [System.Drawing.Icon]::ExtractAssociatedIcon($Src).ToBitmap()
    } else {
        $img = [System.Drawing.Image]::FromFile($Src)
    }

    $size = 512
    $bmp = New-Object System.Drawing.Bitmap $size, $size
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.Clear([System.Drawing.Color]::Transparent)
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic

    $scale = [Math]::Min($size / $img.Width, $size / $img.Height)
    $w = [int]([Math]::Round($img.Width * $scale))
    $h = [int]([Math]::Round($img.Height * $scale))
    $x = [int](($size - $w) / 2)
    $y = [int](($size - $h) / 2)
    $g.DrawImage($img, $x, $y, $w, $h)

    $bmp.Save($Dst, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose()
    $bmp.Dispose()
    $img.Dispose()
    exit 0
}
catch {
    Write-Error $_
    exit 1
}
