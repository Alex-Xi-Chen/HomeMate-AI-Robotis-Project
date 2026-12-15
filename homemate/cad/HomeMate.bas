Attribute VB_Name = "HomeMate"
Option Explicit

' Optional Windows SOLIDWORKS VBA helper. Import this module into an SWP.
' It reads the two placement CSVs and the local STEP masters. It saves only
' in a new folder and never changes application-wide import preferences.
Private sw As SldWorks.SldWorks
Private root As String
Private outputFolder As String

Public Sub BuildHomeMate()
    On Error GoTo Failed
    Set sw = Application.SldWorks
    root = InputBox("Folder containing parts, HM01-Home.csv and HM02-Lift.csv", _
                    "HomeMate", sw.GetCurrentMacroPathFolder)
    If Len(root) = 0 Then Exit Sub
    If Right$(root, 1) <> "\" Then root = root & "\"
    If Dir$(root & "HM01-Home.csv") = "" Or Dir$(root & "HM02-Lift.csv") = "" Then _
        Err.Raise 5, , "Select the unzipped HomeMate-CAD folder."
    outputFolder = root & "HM_Native_" & Format$(Now, "yyyymmdd_hhnnss")
    MkDir outputFolder
    outputFolder = outputFolder & "\"
    BuildPose "HM01-Home", 45
    BuildPose "HM02-Lift", 47
    MsgBox "Created two assemblies in " & outputFolder, vbInformation
    Exit Sub
Failed:
    MsgBox "HomeMate stopped. " & Err.Description & vbCrLf & outputFolder, vbExclamation
End Sub

Private Sub SaveNew(ByVal model As SldWorks.ModelDoc2, ByVal dest As String)
    Dim errors As Long, warnings As Long
    If Dir$(dest) <> "" Then Err.Raise 5, , "File already exists: " & dest
    model.ClearSelection2 True
    model.ViewZoomtofit2
    If Not model.Extension.SaveAs(dest, swSaveAsCurrentVersion, swSaveAsOptions_Silent, _
                                  Nothing, errors, warnings) Then _
        Err.Raise 5, , "Save failed (" & errors & "): " & dest
End Sub

Private Sub ImportPart(ByVal code As String, ByVal rgbHex As String, ByVal dest As String)
    Dim source As String, arg As String, errors As Long, i As Long
    Dim model As SldWorks.ModelDoc2, part As SldWorks.PartDoc
    Dim data As Object, bodies As Variant, properties As Variant
    source = root & "parts\" & code & ".step"
    If Dir$(source) = "" Then Err.Raise 5, , "Missing " & source
    If Not sw.GetOpenDocumentByName(source) Is Nothing Then _
        Err.Raise 5, , "Close this part first: " & source
    If sw.GetUserPreferenceToggle(swMultiCAD_Enable3DInterconnect) Then
        arg = ""
        Set data = sw.GetImportFileData(source)
    Else
        arg = "r"
    End If
    Set model = sw.LoadFile4(source, arg, data, errors)
    If model Is Nothing Then Err.Raise 5, , "Import failed (" & errors & "): " & code
    If model.GetType <> swDocPART Then Err.Raise 5, , "Expected part: " & code
    Set part = model
    bodies = part.GetBodies2(swSolidBody, False)
    If Not IsArray(bodies) Then Err.Raise 5, , "No solid in " & code
    If UBound(bodies) <> 0 Then Err.Raise 5, , "Expected a single solid in " & code
    properties = model.MaterialPropertyValues
    If IsArray(properties) Then
        For i = 0 To 2
            properties(i) = CLng("&H" & Mid$(rgbHex, 1 + 2 * i, 2)) / 255#
        Next i
        model.MaterialPropertyValues = properties
    End If
    SaveNew model, dest
    sw.CloseDoc model.GetTitle
End Sub

Private Sub BuildPose(ByVal pose As String, ByVal count As Long)
    Dim names() As String, axes() As String, values() As Double
    Dim model As SldWorks.ModelDoc2, assy As SldWorks.AssemblyDoc
    Dim component As SldWorks.Component2
    Dim path As String, row As String, template As String, code As String
    Dim fileNo As Integer, i As Long, j As Long
    Dim fields As Variant, added As Variant, actual As Variant
    Dim paths As Variant, matrices As Variant, systems As Variant
    Dim rows() As String
    ReDim rows(count - 1)
    ReDim names(count - 1)
    ReDim axes(count - 1)
    ReDim values(16 * count - 1)
    fileNo = FreeFile
    Open root & pose & ".csv" For Input As #fileNo
    Line Input #fileNo, row
    Do While Not EOF(file) And i < count
        Line Input #fileNo, row
        rows(i) = row
        i = i + 1
    Loop
    Close #fileNo
    If i <> count Then Err.Raise 5, , "Incomplete placement table: " & pose
    For i = 0 To count - 1
        fields = Split(rows(i), ",")
        If UBound(fields) <> 17 Then Err.Raise 5, , "Invalid pose row: " & rows(i)
        code = fields(0)
        If code = "" Or code Like "*[!A-Za-z0-9_]*" Then Err.Raise 5, , "Invalid part ID"
        path = outputFolder & "HM_" & code & ".SLDPRT"
        If Dir$(path) = "" Then ImportPart code, fields(1), path
        names(i) = path
        For j = 0 To 15
            values(16 * i + j) = Val(fields(j + 2))
        Next j
    Next i
    template = sw.GetUserPreferenceStringValue(swDefaultTemplateAssembly)
    Set model = sw.NewDocument(template, 0, 0, 0)
    If model Is Nothing Then Err.Raise 5, , "Check the default assembly template."
    Set assy = model
    paths = names
    matrices = values
    systems = axes
    added = assy.AddComponents3((paths), (matrices), (systems))
    If Not IsArray(added) Then Err.Raise 5, , "No components inserted."
    If UBound(added) + 1 <> count Then Err.Raise 5, , "Incomplete assembly: " & pose
    For i = 0 To count - 1
        Set component = added(i)
        If component Is Nothing Then Err.Raise 5, , "Missing component " & names(i)
        actual = component.Transform2.ArrayData
        For j = 0 To 12
            If Abs(actual(j) - values(16 * i + j)) > 0.000001 Then _
                Err.Raise 5, , "Unexpected transform: " & names(i)
        Next j
        If Not component.IsFixed Then
            If Not component.Select4(False, Nothing, False) Then _
                Err.Raise 5, , "Cannot select: " & names(i)
            assy.FixComponent
            model.ClearSelection2 True
        End If
    Next i
    model.ForceRebuild3 False
    SaveNew model, outputFolder & pose & ".SLDASM"
End Sub
