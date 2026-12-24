# Steward's line to Microsoft Word (word_app.py runs this). It talks to the Word that is already open,
# so the mouse, the keyboard and the window in front are left alone.
# In: one JSON job on standard input. Out: one JSON answer.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false

function Answer($data) {
    [Console]::Out.Write((ConvertTo-Json -InputObject $data -Depth 5 -Compress))
    exit 0
}

# Word only adds itself to Windows' list of running programs once another window has been in front.
# Until then, ask its window directly.
function Get-WordFromWindow {
    Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class StewardWord {
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string kind, string title);
    [DllImport("oleacc.dll")]
    static extern int AccessibleObjectFromWindow(IntPtr window, uint id, ref Guid type,
        [MarshalAs(UnmanagedType.IDispatch)] out object found);
    public static object Find() {
        IntPtr top = IntPtr.Zero;
        while ((top = FindWindowEx(IntPtr.Zero, top, "OpusApp", null)) != IntPtr.Zero) {
            IntPtr page = top;
            foreach (string kind in new[] { "_WwF", "_WwB", "_WwG" }) {
                page = FindWindowEx(page, IntPtr.Zero, kind, null);
                if (page == IntPtr.Zero) break;
            }
            if (page == IntPtr.Zero) continue;
            Guid dispatch = new Guid("00020400-0000-0000-C000-000000000046");
            object found;
            if (AccessibleObjectFromWindow(page, 0xFFFFFFF0, ref dispatch, out found) == 0) return found;
        }
        return null;
    }
}
'@
    $window = [StewardWord]::Find()
    if ($null -ne $window) { $window.Application }
}

function Get-Paragraphs($doc) {
    $texts = New-Object Collections.ArrayList
    foreach ($p in $doc.Paragraphs) {
        if ($texts.Count -ge $job.most) { break }
        [void]$texts.Add([string]$p.Range.Text)
    }
    , $texts
}

# What was drawn with a pen (ink), also inside groups and drawing canvases. Shapes and pictures are only counted.
function Get-Drawings($doc) {
    $found = @{ ink = (New-Object Collections.ArrayList); shapes = 0; pictures = 0 }
    $layers = @($doc.Shapes)
    try { $layers += $doc.Sections.Item(1).Headers.Item(1).Shapes } catch { }  # every header and footer is in here
    foreach ($layer in $layers) {
        foreach ($shape in $layer) {
            $type = [int]$shape.Type
            $inside = $null
            if ($type -eq 6) { $inside = $shape.GroupItems } elseif ($type -eq 20) { $inside = $shape.CanvasItems }
            if ($type -in 22, 23) { [void]$found.ink.Add($shape); continue }
            if ($null -ne $inside) {
                $pens = @($inside | Where-Object { [int]$_.Type -in 22, 23 })
                if ($pens.Count -gt 0 -and $pens.Count -eq $inside.Count) { [void]$found.ink.Add($shape); continue }
                foreach ($pen in $pens) { [void]$found.ink.Add($pen) }
            }
            if ($type -in 11, 13) { $found.pictures++ } else { $found.shapes++ }
        }
    }
    foreach ($picture in $doc.InlineShapes) {
        if (Test-InlineInk $picture) { [void]$found.ink.Add($picture) } else { $found.pictures++ }
    }
    $found
}

# Ink that sits in a line of text. Word has no type for that, so look at how it's stored.
function Test-InlineInk($picture) {
    if ([int]$picture.Type -in 3, 4) { return $false }  # an ordinary picture
    try { $picture.Range.WordOpenXML -match '<w14:contentPart|/ink/ink\d' } catch { $false }
}

# The place of some words in a paragraph. Links and other fields hide extra characters, which shifts
# the positions, so check the words there and otherwise let Word search for them.
function Find-Place($doc, $change) {
    $paragraph = $doc.Paragraphs.Item([int]$change.p).Range
    $start = $paragraph.Start + [int]$change.start
    $place = $doc.Range($start, $start + $change.old.Length)
    if ($change.old.Length -eq 0) {
        # An insertion: check the words just before it instead.
        $before = [string]$change.before
        if ($before.Length -eq 0) { return $place }
        if ([string]$doc.Range($start - $before.Length, $start).Text -ceq $before) { return $place }
        if ($change.end) {
            $at = $paragraph.End - 1
            return $doc.Range($at, $at)
        }
        return $null
    }
    if ([string]$place.Text -ceq $change.old) { return $place }
    if ($change.old.Length -gt 120) { return $null }
    $place = $doc.Range($paragraph.Start, $paragraph.End)
    for ($i = 0; $i -lt [int]$change.nth; $i++) {
        if (-not $place.Find.Execute($change.old.Replace('^', '^^'), $true)) { return $null }
        if ($place.End -gt $paragraph.End) { return $null }
        if ($i + 1 -lt [int]$change.nth) { $place.SetRange($place.End, $paragraph.End) }
    }
    if ([string]$place.Text -ceq $change.old) { return $place }
    $null
}

try {
    $job = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $word = $null
    try { $word = [Runtime.InteropServices.Marshal]::GetActiveObject('Word.Application') } catch { }
    $empty = $false
    if ($null -ne $word) { try { $empty = $word.Documents.Count -eq 0 } catch { } }
    if ($null -eq $word -or $empty) {
        $other = Get-WordFromWindow
        if ($null -ne $other) { $word = $other }
    }
    if ($null -eq $word) { Answer @{ problem = 'closed' } }
    for ($try = 1; $try -le 8; $try++) {  # Word can be busy for a moment, so give it a few seconds
        try { [void]$word.Documents.Count; break } catch { Start-Sleep -Milliseconds 400 }
    }
    if ($word.Documents.Count -eq 0) {
        if ($word.ProtectedViewWindows.Count -gt 0) { Answer @{ problem = 'protected' } }
        Answer @{ problem = 'no document' }
    }

    if ($job.do -eq 'read') {
        $doc = $word.ActiveDocument
        $selected = ''
        if ($word.Selection.Start -ne $word.Selection.End) { $selected = [string]$word.Selection.Text }
        $drawn = Get-Drawings $doc
        Answer @{ ink = $drawn.ink.Count; shapes = $drawn.shapes; pictures = $drawn.pictures; doc = $doc.FullName; name = $doc.Name; paragraphs = (Get-Paragraphs $doc); selected = $selected
                  more = ($doc.Paragraphs.Count -gt $job.most) }
    }

    # do = change
    $doc = $null
    foreach ($d in $word.Documents) { if ($d.FullName -eq $job.doc) { $doc = $d } }
    if ($null -eq $doc) { Answer @{ problem = 'no document' } }
    if ($doc.ProtectionType -ne -1) { Answer @{ problem = 'locked' } }
    $done = New-Object Collections.ArrayList
    $saved = $false
    $word.UndoRecord.StartCustomRecord('Steward')  # so one Ctrl+Z takes the whole job back
    try {
        # They come last one first, so a change never moves the ones still to do.
        foreach ($change in $job.changes) {
            if (Test-Path -LiteralPath $job.stop) { break }
            try {
                $place = Find-Place $doc $change
                if ($null -eq $place) { continue }
                if ($null -ne $change.new -and $change.new -cne $change.old) { $place.Text = [string]$change.new }
                if ($null -ne $change.highlight) { $place.HighlightColorIndex = [int]$change.highlight }
                if ($null -ne $change.bold) { $place.Font.Bold = [int]$change.bold }
                if ($null -ne $change.italic) { $place.Font.Italic = [int]$change.italic }
                if ($null -ne $change.underline) { $place.Font.Underline = [int]$change.underline }
                [void]$done.Add([int]$change.id)
            } catch {
                if ($done.Count -eq 0) { throw }  # nothing worked yet: say why. Otherwise report what was done
            }
        }
    } finally {
        $word.UndoRecord.EndCustomRecord()
    }
    $erased = 0
    $left = 0
    if ($job.erase) {
        $word.UndoRecord.StartCustomRecord('Steward: erase drawings')
        try {
            foreach ($ink in (Get-Drawings $doc).ink) {
                if (Test-Path -LiteralPath $job.stop) { break }
                try { $ink.Delete(); $erased++ } catch { }
            }
        } finally {
            $word.UndoRecord.EndCustomRecord()
        }
        $left = (Get-Drawings $doc).ink.Count  # look again, so he never says it's gone when it isn't
    }
    if ($job.save -and $doc.Path -and -not (Test-Path -LiteralPath $job.stop)) { $doc.Save(); $saved = $true }
    Answer @{ done = $done; saved = $saved; erased = $erased; left = $left }
} catch {
    $e = $_.Exception
    while ($null -ne $e.InnerException) { $e = $e.InnerException }
    # These two mean Word is waiting for the user, for example with a box open.
    if ($e.HResult -in -2147418111, -2147417846) { Answer @{ problem = 'busy' } }
    Answer @{ problem = 'error'; detail = $e.Message }
}
