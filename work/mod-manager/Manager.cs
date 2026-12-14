using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

using Row = System.Collections.Generic.Dictionary<string, object>;

sealed class ManagerWindow : Form
{
    static readonly Color Ink = Color.FromArgb(242, 229, 211);
    static readonly Color Muted = Color.FromArgb(191, 170, 168);
    static readonly Color Canvas = Color.FromArgb(17, 14, 19);
    static readonly Color Surface = Color.FromArgb(31, 24, 31);
    static readonly Color Wine = Color.FromArgb(69, 28, 38);
    static readonly Color Edge = Color.FromArgb(102, 73, 63);
    static readonly Color Accent = Color.FromArgb(224, 182, 105);
    static readonly Color Alert = Color.FromArgb(255, 159, 147);
    static readonly Color ActiveInk = Color.FromArgb(189, 210, 162);
    readonly ListView library = new ListView();
    readonly Panel libraryPage = new Panel();
    readonly Panel settingsPage = new Panel();
    readonly Button galleryButton = MakeButton("Animation Gallery");
    Process galleryProcess;
    readonly Button libraryTab = MakeButton("Biblioteca");
    readonly Button executableTab = MakeButton("Executável");
    readonly TextBox executable = new TextBox();
    readonly Label portVersion = new Label();
    readonly Button browse = MakeButton("Selecionar executável", true);
    readonly ContextMenuStrip actions = new ContextMenuStrip();
    readonly ToolStripMenuItem toggleAction = new ToolStripMenuItem();
    readonly ToolStripMenuItem deleteAction = new ToolStripMenuItem("Excluir mod");
    readonly ImageList rowHeight = new ImageList();
    readonly Label summary = new Label();
    readonly Label itemName = new Label();
    readonly TextBox details = new TextBox();
    readonly TextBox warning = new TextBox();
    readonly Label footer = new Label();
    readonly Button play = MakeButton("Jogar com mods", true);
    readonly Button clean = MakeButton("Jogar sem mods");
    readonly Button folder = MakeButton("Importar pasta");
    readonly Button import = MakeButton("Importar arquivo");
    readonly Button delete = MakeButton("Excluir mod");
    readonly string backend = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "..", "work", "mod-manager", "manager.py"));
    bool busy;
    bool refreshing;
    int activeCount;
    string version;
    List<string> unsupported = new List<string>();
    List<Row> collisions = new List<Row>();

    public ManagerWindow()
    {
        Text = "Gerenciador de mods | Castlevania";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        ClientSize = new Size(1100, 745);
        MinimumSize = new Size(915, 680);
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Canvas;
        ForeColor = Ink;
        Font = new Font("Segoe UI", 10);
        AutoScaleMode = AutoScaleMode.Dpi;

        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(24, 18, 24, 12), ColumnCount = 1, RowCount = 4 };
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 152));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 71));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 34));
        Controls.Add(layout);

        layout.Controls.Add(new Masthead { Dock = DockStyle.Fill, Margin = new Padding(0, 0, 0, 10) }, 0, 0);
        var tabs = new TableLayoutPanel { Dock = DockStyle.Fill, RowCount = 2, ColumnCount = 1, Margin = new Padding(0) };
        tabs.RowStyles.Add(new RowStyle(SizeType.Absolute, 41));
        tabs.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        var tabBar = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 4, Margin = new Padding(0), BackColor = Surface };
        tabBar.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 148));
        tabBar.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 148));
        tabBar.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        tabBar.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 197));
        tabBar.Controls.Add(galleryButton, 3, 0);
        galleryButton.ForeColor = Accent;
        galleryButton.Click += (s, e) => OpenGallery();
        tabBar.Controls.Add(libraryTab, 0, 0);
        tabBar.Controls.Add(executableTab, 1, 0);
        libraryTab.Click += (s,e) => SelectPage(false);
        executableTab.Click += (s,e) => SelectPage(true);
        tabs.Controls.Add(tabBar, 0, 0);
        var pageStack = new Panel { Dock = DockStyle.Fill, BackColor = Canvas, Margin = new Padding(0) };
        libraryPage.Dock = settingsPage.Dock = DockStyle.Fill;
        libraryPage.Padding = new Padding(0, 8, 0, 0);
        settingsPage.Padding = new Padding(0, 14, 0, 0);
        pageStack.Controls.Add(settingsPage);
        pageStack.Controls.Add(libraryPage);
        tabs.Controls.Add(pageStack, 0, 1);
        layout.Controls.Add(tabs, 0, 1);
        settingsPage.Controls.Add(ExecutablePane());
        SelectPage(false);

        var catalog = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 2, Margin = new Padding(0) };
        catalog.RowStyles.Add(new RowStyle(SizeType.Absolute, 54));
        catalog.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        libraryPage.Controls.Add(catalog);

        var toolbar = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, Margin = new Padding(0) };
        toolbar.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        toolbar.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 157));
        toolbar.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 148));
        summary.Dock = DockStyle.Fill;
        summary.TextAlign = ContentAlignment.MiddleLeft;
        summary.Font = new Font(Font, FontStyle.Bold);
        toolbar.Controls.Add(summary, 0, 0);
        toolbar.Controls.Add(import, 1, 0);
        toolbar.Controls.Add(folder, 2, 0);
        catalog.Controls.Add(toolbar, 0, 0);

        var content = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, Margin = new Padding(0) };
        content.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 57));
        content.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 43));
        library.Dock = DockStyle.Fill;
        library.View = View.Details;
        library.FullRowSelect = true;
        library.MultiSelect = false;
        library.HideSelection = false;
        library.CheckBoxes = true;
        library.BackColor = Surface;
        library.ForeColor = Ink;
        library.BorderStyle = BorderStyle.None;
        library.OwnerDraw = true;
        rowHeight.ImageSize = new Size(1, 33);
        library.SmallImageList = rowHeight;
        library.DrawColumnHeader += DrawListHeader;
        library.DrawSubItem += DrawListCell;
        library.Columns.Add("Mod", 325);
        library.Columns.Add("Estado", 118);
        library.Resize += (s, e) => ResizeListColumns();
        library.ItemCheck += ChangeCheck;
        library.SelectedIndexChanged += (s, e) => UpdateDetails();
        SetContextMenu();
        content.Controls.Add(library, 0, 0);
        var side = new TableLayoutPanel { Dock = DockStyle.Fill, BackColor = Surface, Padding = new Padding(14, 10, 14, 9), Margin = new Padding(12, 0, 0, 0), ColumnCount = 1, RowCount = 4 };
        side.RowStyles.Add(new RowStyle(SizeType.Absolute, 37));
        side.RowStyles.Add(new RowStyle(SizeType.Percent, 57));
        side.RowStyles.Add(new RowStyle(SizeType.Percent, 43));
        side.RowStyles.Add(new RowStyle(SizeType.Absolute, 45));
        itemName.Dock = DockStyle.Fill;
        itemName.Font = new Font(Font.FontFamily, 13, FontStyle.Bold);
        itemName.ForeColor = Accent;
        side.Controls.Add(itemName, 0, 0);
        SetupText(details, Ink);
        SetupText(warning, Alert);
        side.Controls.Add(details, 0, 1);
        side.Controls.Add(warning, 0, 2);
        delete.Anchor = AnchorStyles.Left | AnchorStyles.Top;
        delete.Width = 133;
        side.Controls.Add(delete, 0, 3);
        content.Controls.Add(side, 1, 0);
        catalog.Controls.Add(content, 0, 1);

        var launch = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, Padding = new Padding(0, 15, 0, 8), Margin = new Padding(0) };
        launch.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        launch.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 168));
        launch.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 181));
        launch.Controls.Add(new Label { Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleLeft,
            Text = "Arraste um RAR, ZIP, DAR ou uma pasta para a biblioteca.", ForeColor = Muted }, 0, 0);
        launch.Controls.Add(clean, 1, 0);
        launch.Controls.Add(play, 2, 0);
        layout.Controls.Add(launch, 0, 2);
        footer.Dock = DockStyle.Fill;
        footer.TextAlign = ContentAlignment.MiddleLeft;
        footer.ForeColor = Muted;
        footer.AutoEllipsis = true;
        layout.Controls.Add(footer, 0, 3);

        foreach (var control in new Control[] { this, layout, library, libraryPage, side, details, warning })
        {
            control.AllowDrop = true;
            control.DragEnter += DropEnter;
            control.DragDrop += async (s, e) =>
            {
                if (!busy && e.Data.GetDataPresent(DataFormats.FileDrop))
                    await ImportFiles((string[])e.Data.GetData(DataFormats.FileDrop));
            };
        }
        import.Click += async (s, e) =>
        {
            using (var dialog = new OpenFileDialog { Multiselect = true, Filter = "Pacotes de mods|*.rar;*.zip;*.dar" })
                if (dialog.ShowDialog(this) == DialogResult.OK) await ImportFiles(dialog.FileNames);
        };
        folder.Click += async (s, e) =>
        {
            using (var dialog = new FolderBrowserDialog { Description = "Selecione a pasta do mod", ShowNewFolderButton = false })
                if (dialog.ShowDialog(this) == DialogResult.OK) await ImportFiles(new[] { dialog.SelectedPath });
        };
        delete.Click += async (s, e) => await DeleteSelected();
        play.Click += async (s, e) => await Run("Preparando o perfil com mods…", "play", "modded");
        clean.Click += async (s, e) => await Run("Preparando o perfil limpo…", "play", "clean");
        Shown += async (s, e) => await Run("Abrindo a biblioteca…", "state");
        UpdateDetails();
    }

    static Button MakeButton(string text, bool primary = false)
    {
        var result = new PanelButton { Text = text, Dock = DockStyle.Fill, Height = 36,
            Margin = new Padding(5, 4, 2, 5), FlatStyle = FlatStyle.Flat,
            BackColor = primary ? Accent : Surface, ForeColor = primary ? Canvas : Ink,
            Cursor = Cursors.Hand, UseVisualStyleBackColor = false };
        result.FlatAppearance.BorderColor = Edge;
        result.FlatAppearance.MouseOverBackColor = primary ? Color.FromArgb(241, 203, 129) : Wine;
        return result;
    }

    sealed class PanelButton : Button
    {
        protected override void OnPaint(PaintEventArgs e)
        {
            var hot = Enabled && ClientRectangle.Contains(PointToClient(Cursor.Position));
            var background = Enabled ? (hot ? FlatAppearance.MouseOverBackColor : BackColor) : Surface;
            using (var fill = new SolidBrush(background)) e.Graphics.FillRectangle(fill, ClientRectangle);
            using (var edge = new Pen(Focused ? Accent : Edge))
                e.Graphics.DrawRectangle(edge, 0, 0, Width - 1, Height - 1);
            TextRenderer.DrawText(e.Graphics, Text, Font, ClientRectangle, Enabled ? ForeColor : Muted,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
        }
    }

    void SelectPage(bool settings)
    {
        libraryPage.Visible = !settings;
        settingsPage.Visible = settings;
        libraryTab.BackColor = settings ? Surface : Wine;
        executableTab.BackColor = settings ? Wine : Surface;
        libraryTab.ForeColor = settings ? Muted : Accent;
        executableTab.ForeColor = settings ? Accent : Muted;
    }

    static void SetupText(TextBox text, Color color)
    {
        text.Dock = DockStyle.Fill;
        text.Multiline = true;
        text.ReadOnly = true;
        text.BorderStyle = BorderStyle.None;
        text.BackColor = Surface;
        text.ForeColor = color;
        text.TextChanged += (s, e) => UpdateScroll(text);
        text.Resize += (s, e) => UpdateScroll(text);
    }

    static void UpdateScroll(TextBox text)
    {
        if (text.Width < 30 || text.Height < 18) return;
        var required = TextRenderer.MeasureText(text.Text, text.Font, new Size(text.Width - 10, 0),
                                                TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl);
        var style = required.Height > text.Height - 4 ? ScrollBars.Vertical : ScrollBars.None;
        if (text.ScrollBars != style) text.ScrollBars = style;
    }

    void ResizeListColumns()
    {
        var scrollbar = 28 + library.Items.Count * rowHeight.ImageSize.Height > library.ClientSize.Height
            ? SystemInformation.VerticalScrollBarWidth : 0;
        library.Columns[0].Width = Math.Max(190, library.ClientSize.Width - library.Columns[1].Width - scrollbar);
    }

    Control ExecutablePane()
    {
        var settings = new TableLayoutPanel { Dock = DockStyle.Top, Height = 220, ColumnCount = 1,
            RowCount = 4, BackColor = Surface, Padding = new Padding(20, 14, 20, 14) };
        settings.RowStyles.Add(new RowStyle(SizeType.Absolute, 44));
        settings.RowStyles.Add(new RowStyle(SizeType.Absolute, 34));
        settings.RowStyles.Add(new RowStyle(SizeType.Absolute, 53));
        settings.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        settings.Controls.Add(new Label { Dock = DockStyle.Fill, Text = "Executável do jogo", ForeColor = Accent,
            Font = new Font("Georgia", 17), TextAlign = ContentAlignment.MiddleLeft }, 0, 0);
        portVersion.Dock = DockStyle.Fill;
        portVersion.ForeColor = Muted;
        portVersion.TextAlign = ContentAlignment.MiddleLeft;
        settings.Controls.Add(portVersion, 0, 1);
        var pathRow = new TableLayoutPanel { Dock = DockStyle.Fill, Margin = new Padding(0), ColumnCount = 2 };
        pathRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        pathRow.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 186));
        executable.ReadOnly = true;
        executable.BorderStyle = BorderStyle.FixedSingle;
        executable.BackColor = Canvas;
        executable.ForeColor = Ink;
        executable.AccessibleName = "Caminho do executável selecionado";
        executable.Dock = DockStyle.Fill;
        executable.Margin = new Padding(0, 14, 12, 0);
        pathRow.Controls.Add(executable, 0, 0);
        pathRow.Controls.Add(browse, 1, 0);
        settings.Controls.Add(pathRow, 0, 2);
        settings.Controls.Add(new Label { Dock = DockStyle.Fill, ForeColor = Muted,
            Text = "A escolha vale para os dois perfis. O gerenciador prepara uma cópia para iniciar o jogo.",
            TextAlign = ContentAlignment.MiddleLeft }, 0, 3);
        browse.Click += async (s, e) =>
        {
            using (var dialog = new OpenFileDialog { Title = "Selecionar o executável do Castlevania",
                Filter = "Castlevania (Castlevania.exe)|Castlevania.exe|Executáveis do Windows|*.exe",
                FileName = executable.Text, CheckFileExists = true })
                if (dialog.ShowDialog(this) == DialogResult.OK)
                    await Run("Verificando o executável…", "set-executable", dialog.FileName);
        };
        return settings;
    }

    void SetContextMenu()
    {
        actions.BackColor = Surface;
        actions.ForeColor = Ink;
        actions.Renderer = new ActionRenderer();
        actions.ShowImageMargin = false;
        actions.Items.AddRange(new ToolStripItem[] { toggleAction, deleteAction });
        toggleAction.ForeColor = Ink;
        deleteAction.ForeColor = Alert;
        toggleAction.Click += async (s, e) =>
        {
            var row = Selected();
            if (row != null)
                await Run("Atualizando mods ativos…", "toggle", (string)row["id"], (bool)row["enabled"] ? "off" : "on");
        };
        deleteAction.Click += async (s, e) => await DeleteSelected();
        library.MouseUp += (s, e) =>
        {
            if (e.Button != MouseButtons.Right) return;
            var item = library.GetItemAt(e.X, e.Y);
            if (item == null) return;
            item.Selected = item.Focused = true;
            ShowActions(e.Location);
        };
        library.KeyDown += (s, e) =>
        {
            if (e.KeyCode != Keys.Apps && !(e.Shift && e.KeyCode == Keys.F10)) return;
            if (library.SelectedItems.Count != 1) return;
            var cell = library.SelectedItems[0].Bounds;
            ShowActions(new Point(cell.Left + 20, cell.Bottom));
            e.SuppressKeyPress = true;
        };
    }

    void ShowActions(Point position)
    {
        var row = Selected();
        if (busy || row == null) return;
        toggleAction.Text = (bool)row["enabled"] ? "Desativar mod" : "Ativar mod";
        toggleAction.Enabled = (bool)row["enabled"] || (bool)row["available"];
        actions.Show(library, position);
    }

    async Task DeleteSelected()
    {
        var row = Selected();
        if (busy || row == null) return;
        if (MessageBox.Show(this, "Excluir “" + row["name"] + "” da biblioteca?", "Excluir mod",
            MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) == DialogResult.Yes)
            await Run("Excluindo mod…", "delete", (string)row["id"]);
    }

    sealed class ActionRenderer : ToolStripProfessionalRenderer
    {
        protected override void OnRenderToolStripBackground(ToolStripRenderEventArgs e)
        {
            using (var fill = new SolidBrush(Surface)) e.Graphics.FillRectangle(fill, e.AffectedBounds);
        }

        protected override void OnRenderMenuItemBackground(ToolStripItemRenderEventArgs e)
        {
            using (var fill = new SolidBrush(e.Item.Selected ? Wine : Surface))
                e.Graphics.FillRectangle(fill, new Rectangle(Point.Empty, e.Item.Size));
        }

        protected override void OnRenderToolStripBorder(ToolStripRenderEventArgs e)
        {
            using (var border = new Pen(Edge))
                e.Graphics.DrawRectangle(border, 0, 0, e.ToolStrip.Width - 1, e.ToolStrip.Height - 1);
        }
    }

    void DrawListHeader(object sender, DrawListViewColumnHeaderEventArgs e)
    {
        using (var background = new SolidBrush(Wine)) e.Graphics.FillRectangle(background, e.Bounds);
        var text = new Rectangle(e.Bounds.Left + 12, e.Bounds.Top, e.Bounds.Width - 12, e.Bounds.Height);
        TextRenderer.DrawText(e.Graphics, e.Header.Text, Font, text, Accent, TextFormatFlags.VerticalCenter);
    }

    void DrawListCell(object sender, DrawListViewSubItemEventArgs e)
    {
        var bounds = e.Bounds;
        var background = e.Item.Selected ? Wine : (e.ItemIndex % 2 == 0 ? Surface : Color.FromArgb(26, 21, 28));
        using (var fill = new SolidBrush(background)) e.Graphics.FillRectangle(fill, bounds);
        using (var line = new Pen(Color.FromArgb(50, 36, 45)))
            e.Graphics.DrawLine(line, bounds.Left, bounds.Bottom - 1, bounds.Right, bounds.Bottom - 1);
        var text = Rectangle.FromLTRB(bounds.Left + 12, bounds.Top, bounds.Right - 6, bounds.Bottom);
        var color = e.Item.ForeColor;
        if (e.ColumnIndex == 0)
        {
            var box = new Rectangle(bounds.Left + 5, bounds.Top + (bounds.Height - 13) / 2, 13, 13);
            using (var edge = new Pen(e.Item.Checked ? Accent : Muted)) e.Graphics.DrawRectangle(edge, box);
            if (e.Item.Checked)
            {
                using (var tick = new Pen(Accent, 1.8f))
                    e.Graphics.DrawLines(tick, new[] {new Point(box.Left+2,box.Top+7), new Point(box.Left+5,box.Top+10),
                                                     new Point(box.Left+11,box.Top+3)});
            }
            text.X += 16;
            text.Width = Math.Max(1, text.Width - 16);
        }
        else
            color = e.SubItem.Text == "Conflito" ? Alert : e.Item.Checked ? ActiveInk : Muted;
        TextRenderer.DrawText(e.Graphics, e.SubItem.Text, Font, text, color,
            TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine | TextFormatFlags.EndEllipsis);
    }

    sealed class Masthead : Panel
    {
        readonly Image crest;
        readonly Font title = new Font("Palatino Linotype", 34, FontStyle.Bold);
        readonly Font subtitle = new Font("Palatino Linotype", 14, FontStyle.Italic);
        readonly Font feature = new Font("Segoe UI", 9, FontStyle.Bold);

        public Masthead()
        {
            DoubleBuffered = true;
            ResizeRedraw = true;
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("Castlevania.Crest.png"))
                if (stream != null)
                    using (var artwork = Image.FromStream(stream)) crest = new Bitmap(artwork);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var r = ClientRectangle;
            if (r.Width < 2 || r.Height < 2) return;
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            using (var shade = new LinearGradientBrush(r, Color.FromArgb(49, 20, 29), Color.FromArgb(20, 17, 24), 19f))
                g.FillRectangle(shade, r);
            using (var border = new Pen(Edge))
            {
                g.DrawRectangle(border, 0, 0, r.Width - 1, r.Height - 1);
                g.DrawRectangle(border, 5, 5, r.Width - 11, r.Height - 11);
                for (int i = 0; i < 3; i++)
                {
                    int left = r.Right - 327 + i * 44, right = r.Right - 110 + i * 22;
                    using (var arch = new GraphicsPath())
                    {
                        arch.AddBezier(left, r.Bottom - 7, left, 55, left + 7, 24, (left + right) / 2, 10 + i * 5);
                        arch.AddBezier((left + right) / 2, 10 + i * 5, right - 7, 24, right, 55, right, r.Bottom - 7);
                        g.DrawPath(border, arch);
                    }
                }
            }
            if (crest != null)
            {
                int width = Math.Min(136, r.Height - 12);
                g.DrawImage(crest, r.Right - width - 21, (r.Height - width) / 2, width, width);
            }
            using (var gold = new SolidBrush(Accent))
            using (var ivory = new SolidBrush(Ink))
            {
                g.DrawString("Castlevania", title, gold, 27, 13);
                g.DrawString("Curse of Darkness", subtitle, ivory, 31, 70);
                g.DrawString("GERENCIADOR DE MODS", feature, gold, 32, 106);
                g.FillPolygon(gold, new[] { new Point(195,113), new Point(200,109), new Point(205,113), new Point(200,117) });
            }
            using (var line = new Pen(Edge)) g.DrawLine(line, 210, 113, 376, 113);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing) { if (crest != null) crest.Dispose(); title.Dispose(); subtitle.Dispose(); feature.Dispose(); }
            base.Dispose(disposing);
        }
    }

    void DropEnter(object sender, DragEventArgs e)
    {
        e.Effect = !busy && e.Data.GetDataPresent(DataFormats.FileDrop) ? DragDropEffects.Copy : DragDropEffects.None;
    }

    Task ImportFiles(IEnumerable<string> files)
    {
        return Run("Importando para a biblioteca…", new[] { "import" }.Concat(files).ToArray());
    }

    Row Selected()
    {
        return library.SelectedItems.Count == 1 ? (Row)library.SelectedItems[0].Tag : null;
    }

    void ChangeCheck(object sender, ItemCheckEventArgs e)
    {
        if (refreshing) return;
        var row = (Row)library.Items[e.Index].Tag;
        var on = e.NewValue == CheckState.Checked;
        e.NewValue = e.CurrentValue;
        if (on && !(bool)row["available"]) return;
        if (!busy) BeginInvoke((Action)(async () =>
        {
            if (!busy) await Run("Atualizando mods ativos…", "toggle", (string)row["id"], on ? "on" : "off");
        }));
    }

    static IEnumerable<Row> Rows(object value) { return ((IEnumerable)value).Cast<Row>(); }

    void UpdateDetails()
    {
        var row = Selected();
        itemName.Text = row == null ? "Detalhes do mod" : (string)row["name"];
        if (row == null)
            details.Text = "Selecione um mod para ver os arquivos. Marque a caixa ao lado dele para ativá-lo.";
        else
        {
            var files = Rows(row["files"]).Select(file => (string)file["path"]).ToArray();
            var note = (string)row["compatibility"];
            details.Text = (string)row["description"] + "\r\n\r\n" +
                (string.IsNullOrEmpty(note) ? "" : note + "\r\n\r\n") + string.Join("\r\n", files);
        }
        var problems = unsupported.Select(name => "Desative " + name + " para jogar nesta versão.");
        warning.Text = string.Join("\r\n\r\n", problems.Concat(collisions.Select(c =>
            string.Join(" × ", ((IEnumerable)c["names"]).Cast<string>()) + "\r\n" +
            string.Join("\r\n", ((IEnumerable)c["reasons"]).Cast<string>()))));
        delete.Enabled = !busy && row != null;
        play.Enabled = !busy && version != null && collisions.Count == 0 && unsupported.Count == 0 && activeCount > 0;
        clean.Enabled = !busy && version != null;
        galleryButton.Enabled = !busy && version == "1.15.0";
        import.Enabled = folder.Enabled = browse.Enabled = !busy;
    }

    void Display(Row result)
    {
        executable.Text = (string)result["executable"];
        version = (string)result["version"];
        portVersion.Text = version == null ? "Selecione o Castlevania.exe da versão 1.4.0, 1.14.1 ou 1.15.0."
            : "Versão detectada " + version + "  ·  Suporte a 1.4.0, 1.14.1 e 1.15.0";
        var selected = Selected();
        var selectedId = selected == null ? "" : (string)selected["id"];
        collisions = Rows(result["conflicts"]).ToList();
        var mods = Rows(result["mods"]).ToList();
        activeCount = mods.Count(mod => (bool)mod["enabled"]);
        unsupported = mods.Where(mod => (bool)mod["enabled"] && !(bool)mod["available"])
            .Select(mod => (string)mod["name"]).ToList();
        var affected = new HashSet<string>(collisions.SelectMany(item => ((IEnumerable)item["ids"]).Cast<string>()));
        refreshing = true;
        library.BeginUpdate();
        try
        {
            library.Items.Clear();
            foreach (var mod in mods)
            {
                var enabled = (bool)mod["enabled"];
                var available = (bool)mod["available"];
                var conflict = affected.Contains((string)mod["id"]);
                var label = (string)mod["name"] + ((bool)mod["experimental"] ? "  (experimental)" : "");
                var state = !available ? "Indisponível" : conflict ? "Conflito" : enabled ? "Ativo" : "Desativado";
                var item = new ListViewItem(new[] { label, state }) { Tag = mod, Checked = enabled,
                    ForeColor = !available ? Muted : conflict ? Alert : Ink };
                library.Items.Add(item);
                if ((string)mod["id"] == selectedId) item.Selected = true;
            }
        }
        finally
        {
            library.EndUpdate();
            refreshing = false;
        }
        ResizeListColumns();
        summary.Text = string.Format("{0} mods  ·  {1} ativos{2}", mods.Count,
            activeCount, collisions.Count > 0 ? "  ·  Conflitos" : "");
    }

    async Task Run(string activity, params string[] args)
    {
        if (busy) return;
        busy = true;
        UpdateDetails();
        footer.Text = activity;
        try
        {
            var result = await Task.Run(() => CallBackend(args));
            if (result.ContainsKey("error")) throw new InvalidOperationException((string)result["error"]);
            Display(result);
            var message = (string)result["message"];
            footer.Text = string.IsNullOrWhiteSpace(message)
                ? (version == null ? "Selecione uma versão na aba Executável." : "Port " + version + "  ·  Saves separados por versão e perfil")
                : message.Replace("\n", "   ");
            if (args[0] == "import" && !message.StartsWith("Importação concluída"))
                MessageBox.Show(this, message, "Resultado da importação", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
        catch (Exception error)
        {
            footer.Text = error.Message;
            MessageBox.Show(this, error.Message, "Gerenciador de mods", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
        finally
        {
            busy = false;
            UpdateDetails();
        }
    }

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool SetForegroundWindow(IntPtr window);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool ShowWindow(IntPtr window, int command);

    void OpenGallery()
    {
        try
        {
            if (galleryProcess != null && !galleryProcess.HasExited)
            {
                galleryProcess.Refresh();
                var window = galleryProcess.MainWindowHandle;
                if (window != IntPtr.Zero) { ShowWindow(window, 9); SetForegroundWindow(window); }
                return;
            }
            if (galleryProcess != null) { galleryProcess.Dispose(); galleryProcess = null; }
            string script = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "Gallery", "gallery.py");
            if (!File.Exists(script)) throw new FileNotFoundException("Animation Gallery não encontrada em " + script);
            galleryProcess = Process.Start(new ProcessStartInfo(PythonCommand()) {
                Arguments = "-B -X utf8 " + Quote(script) + " --gerenciador",
                WorkingDirectory = Path.GetDirectoryName(script),
                UseShellExecute = false, CreateNoWindow = true
            });
            footer.Text = "Animation Gallery aberta. Use Jogar com mods para observar o perfil do gerenciador.";
        }
        catch (Exception error)
        {
            MessageBox.Show(this, error.Message, "Animation Gallery", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    static string PythonCommand()
    {
        string configured = Environment.GetEnvironmentVariable("COD_PYTHON");
        if (!string.IsNullOrWhiteSpace(configured) && File.Exists(configured)) return configured;
        string root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Python");
        if (Directory.Exists(root))
        {
            foreach (string directory in Directory.GetDirectories(root, "pythoncore-*").OrderByDescending(p => p))
            {
                string python = Path.Combine(directory, "python.exe");
                if (File.Exists(python)) return python;
            }
        }
        return "py.exe";
    }

    Row CallBackend(string[] args)
    {
        var serializer = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
        var start = new ProcessStartInfo(PythonCommand()) {
            Arguments = "-X utf8 " + Quote(backend) + " " + string.Join(" ", args.Select(Quote)),
            WorkingDirectory = Path.GetDirectoryName(backend),
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
            RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
        };
        using (var process = Process.Start(start))
        {
            var result = process.StandardOutput.ReadToEndAsync();
            var errors = process.StandardError.ReadToEndAsync();
            process.WaitForExit();
            if (string.IsNullOrWhiteSpace(result.Result))
                throw new InvalidOperationException(string.IsNullOrWhiteSpace(errors.Result) ? "O gerenciador não respondeu." : errors.Result.Trim());
            return serializer.Deserialize<Row>(result.Result);
        }
    }

    static string Quote(string value)
    {
        // The Windows argument parser requires quoting runs of backslashes before quotes and at the end.
        return "\"" + System.Text.RegularExpressions.Regex.Replace(value, "(\\\\*)(\"|$)", m =>
            m.Groups[1].Value + m.Groups[1].Value + (m.Groups[2].Success && m.Groups[2].Value == "\"" ? "\\\"" : "")) + "\"";
    }

    [STAThread]
    static void Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new ManagerWindow());
    }
}
