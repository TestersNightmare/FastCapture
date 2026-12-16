"""FastCapture interface copy. Stable Simplified Chinese command names are the lookup keys.

Each row contains Simplified Chinese, English, Japanese, German and French.
Traditional Chinese uses Windows' script mapping for these same interface strings.
"""
ROWS = """剪贴板记录|Clipboard history|クリップボード履歴|Zwischenablageverlauf|Historique du presse-papiers
当前画面缺少可靠重叠。|The frames lack a reliable overlap.|画像の重なりを確認できません。|Die Bilder haben keine verlässliche Überlappung.|Le chevauchement des images est incertain.
未检测到继续滚动，可能已到页面末尾。|No further scrolling detected. The page may have ended.|続くスクロールを検出できません。末尾の可能性があります。|Kein weiteres Scrollen erkannt. Möglicherweise ist das Seitenende erreicht.|Aucun défilement détecté. La page est peut-être terminée.
目标窗口已移动或被遮挡|The target window moved or is obscured|対象ウィンドウが移動または遮蔽されています|Zielfenster verschoben oder verdeckt|La fenêtre cible a bougé ou est masquée
点击复制 GIF，右键复制原始 WebP|Click to copy GIF, right-click for original WebP|クリックで GIF、右クリックで元の WebP をコピー|Klicken für GIF, Rechtsklick für WebP|Cliquer pour copier le GIF, clic droit pour le WebP original
选择目标目录|Select destination folder|保存先フォルダーを選択|Zielordner auswählen|Choisir le dossier de destination
文件已复制|File copied|ファイルをコピーしました|Datei kopiert|Fichier copié
动图转换失败，已保留原始 WebP|Animation conversion failed; original WebP retained|変換に失敗しました。元の WebP を保持しました|Konvertierung fehlgeschlagen. Original-WebP bleibt erhalten|Conversion échouée. WebP original conservé
复制原始 WebP|Copy original WebP|元の WebP をコピー|Original-WebP kopieren|Copier le WebP original
已保留 WebP 原文件|Original WebP retained|元の WebP を保持しました|Original-WebP beibehalten|WebP original conservé
颜色数量超出 GIF 调色板限制|Too many colors for the GIF palette|GIF の色数制限を超えています|Zu viele Farben für die GIF-Palette|Trop de couleurs pour la palette GIF
GIF 无法保留半透明像素|GIF cannot preserve partial transparency|GIF は半透明を保持できません|GIF kann Teiltransparenz nicht erhalten|GIF ne conserve pas la transparence partielle
GIF 无法精确保留帧时长|GIF cannot preserve frame timing exactly|GIF はフレーム時間を正確に保持できません|GIF kann Bildzeiten nicht exakt erhalten|GIF ne conserve pas exactement la durée des images
无法保留色彩配置或方向信息|Color profile or orientation cannot be preserved|色プロファイルまたは向きを保持できません|Farbprofil oder Ausrichtung kann nicht erhalten werden|Profil colorimétrique ou orientation non conservable
尺寸超出 GIF 限制|Dimensions exceed GIF limits|GIF の寸法制限を超えています|Abmessungen überschreiten das GIF-Limit|Dimensions au-delà des limites GIF
动图解码或编码不可用|Animation decoding or encoding unavailable|アニメーションの変換を利用できません|Animationskodierung nicht verfügbar|Décodage ou encodage indisponible
转换后逐帧校验未通过|Frame verification failed|フレーム検証に失敗しました|Bildprüfung fehlgeschlagen|Vérification des images échouée
特殊符号|Symbols|特殊記号|Sonderzeichen|Symboles
已保存到剪贴板记录|Saved to clipboard history|クリップボード履歴に保存しました|Im Zwischenablageverlauf gespeichert|Enregistré dans l’historique
启用剪贴板记录|Enable clipboard history|クリップボード履歴を有効にする|Zwischenablageverlauf aktivieren|Activer l’historique du presse-papiers
搜索剪贴板记录|Search clipboard history|クリップボード履歴を検索|Zwischenablageverlauf durchsuchen|Rechercher dans l’historique
搜索方式|Search by|検索方法|Suchfeld|Mode de recherche
关键词|Keywords|キーワード|Suchbegriffe|Mots-clés
连续短语|Phrase|フレーズ|Wortgruppe|Expression
全部|All|すべて|Alle|Tout
复制日期|Date copied|コピー日|Kopierdatum|Date de copie
文件名|File name|ファイル名|Dateiname|Nom du fichier
尺寸|Dimensions|寸法|Maße|Dimensions
扩展名|Extension|拡張子|Endung|Extension
路径|Path|パス|Pfad|Chemin
输入文字，多个词用空格分隔|Separate keywords with spaces|キーワードをスペースで区切って入力|Suchbegriffe mit Leerzeichen trennen|Séparez les mots par des espaces
按原顺序搜索短语|Search for an exact phrase|フレーズをそのまま検索|Nach genauer Wortgruppe suchen|Rechercher une expression exacte
搜索文件名|Search file names|ファイル名を検索|Dateinamen suchen|Rechercher un nom de fichier
搜索图片名称、格式或尺寸|Image name, format or dimensions|画像名、形式、寸法|Bildname, Format oder Maße|Nom, format ou dimensions de l’image
搜索文件名、扩展名或路径|File name, extension or path|ファイル名、拡張子、パス|Dateiname, Endung oder Pfad|Nom, extension ou chemin du fichier
搜索文件路径|Search file paths|ファイルパスを検索|Dateipfade suchen|Rechercher un chemin de fichier
搜索符号、名称或 Unicode|Symbol, name or Unicode|記号、名前、Unicode|Symbol, Name oder Unicode|Symbole, nom ou Unicode
箭头、数学、对勾…|Arrow, star, check…|arrow、star、check…|arrow, star, check…|arrow, star, check…
没有匹配结果|No matches|一致する項目がありません|Keine Treffer|Aucun résultat
暂无剪贴板记录|No clipboard history yet|クリップボード履歴はありません|Noch kein Zwischenablageverlauf|Aucun historique pour le moment
选择记录以粘贴|Select an entry to paste|項目を選択して貼り付け|Eintrag zum Einfügen auswählen|Sélectionnez une entrée pour la coller
清空记录|Clear history|履歴を消去|Verlauf leeren|Effacer l’historique
确定清空剪贴板记录吗？|Clear all clipboard history?|クリップボード履歴をすべて消去しますか？|Gesamten Zwischenablageverlauf löschen?|Effacer tout l’historique du presse-papiers ?
剪贴板记录操作失败|Clipboard history operation failed|クリップボード履歴の操作に失敗しました|Aktion für den Zwischenablageverlauf fehlgeschlagen|Échec de l’opération sur l’historique
无法启用 Win+V 快捷键|Unable to enable the Win+V shortcut|Win+V ショートカットを有効にできません|Win+V konnte nicht aktiviert werden|Impossible d’activer le raccourci Win+V
已复制到剪贴板|Copied to clipboard|クリップボードにコピーしました|In die Zwischenablage kopiert|Copié dans le presse-papiers
界面语言|Language|表示言語|Sprache|Langue
跟随系统|System default|システム設定|Systemsprache|Langue du système
设置与帮助|Settings and help|設定とヘルプ|Einstellungen und Hilfe|Réglages et aide
图片浏览器|Image browser|画像ブラウザー|Bildbetrachter|Visionneuse
截图面板|Capture panel|キャプチャパネル|Aufnahmeleiste|Barre de capture
显示截图面板|Show capture panel|キャプチャパネルを表示|Aufnahmeleiste anzeigen|Afficher la barre de capture
关闭按钮行为|Close button action|閉じるボタンの動作|Schließen-Schaltfläche|Action du bouton Fermer
最小化到托盘|Minimize to tray|トレイに最小化|In den Infobereich minimieren|Réduire dans la zone de notification
窗口控制 · 选择最小化或关闭|Choose minimize or close|最小化または閉じる|Minimieren oder schließen|Réduire ou fermer
关闭 FastCapture|Close FastCapture|FastCapture を閉じる|FastCapture schließen|Fermer FastCapture
退出 FastCapture|Quit FastCapture|FastCapture を終了|FastCapture beenden|Quitter FastCapture
关于 FastCapture|About FastCapture|FastCapture について|Über FastCapture|À propos de FastCapture
桌面工具条|Desktop toolbar|デスクトップツールバー|Desktop-Werkzeugleiste|Barre de bureau
开机启动桌面工具条|Start toolbar at sign-in|ログオン時にツールバーを起動|Leiste bei Anmeldung starten|Lancer la barre à la connexion
贴边自动隐藏|Auto-hide at screen edge|画面端で自動的に隠す|Am Bildschirmrand ausblenden|Masquer au bord de l’écran
完成操作后收起|Collapse after use|操作後に折りたたむ|Nach Gebrauch einklappen|Replier après utilisation
自定义快捷键|Keyboard shortcuts|ショートカット設定|Tastenkürzel|Raccourcis clavier
默认保存目录|Default save folder|既定の保存先|Standard-Speicherordner|Dossier de sauvegarde
注册为 Windows 图片查看器|Register as Windows image viewer|Windows の画像ビューアーに登録|Als Windows-Bildbetrachter registrieren|Définir comme visionneuse Windows
Gemini 设置|Gemini settings|Gemini 設定|Gemini-Einstellungen|Réglages Gemini
编辑器操作说明|Editor help|エディターの使い方|Editorhilfe|Aide de l’éditeur
关于|About|このアプリについて|Über|À propos
外观|Appearance|外観|Darstellung|Apparence
黑暗模式|Dark mode|ダークモード|Dunkler Modus|Mode sombre
明亮模式|Light mode|ライトモード|Heller Modus|Mode clair
切换明暗模式|Toggle light/dark mode|明暗を切り替え|Farbschema wechseln|Changer de thème
文件|File|ファイル|Datei|Fichier
编辑|Edit|編集|Bearbeiten|Éditer
打开|Open|開く|Öffnen|Ouvrir
打开文件|Open file|ファイルを開く|Datei öffnen|Ouvrir un fichier
打开图片|Open image|画像を開く|Bild öffnen|Ouvrir une image
保存|Save|保存|Speichern|Enregistrer
保存图片|Save image|画像を保存|Bild speichern|Enregistrer l’image
保存绘图|Save drawing|描画を保存|Zeichnung speichern|Enregistrer le dessin
另存为|Save as|名前を付けて保存|Speichern unter|Enregistrer sous
保存可编辑工程|Save editable project|編集用プロジェクトを保存|Bearbeitbares Projekt speichern|Enregistrer le projet modifiable
不保存|Discard|保存しない|Verwerfen|Ignorer
取消|Cancel|キャンセル|Abbrechen|Annuler
确定|OK|確定|OK|OK
重置|Reset|リセット|Zurücksetzen|Réinitialiser
关闭|Close|閉じる|Schließen|Fermer
删除|Delete|削除|Löschen|Supprimer
帮助|Help|ヘルプ|Hilfe|Aide
设置|Settings|設定|Einstellungen|Réglages
查看|View|表示|Ansicht|Affichage
标签|Tabs|タブ|Tabs|Onglets
最近打开的文件|Recent files|最近開いたファイル|Zuletzt geöffnet|Fichiers récents
在文件夹中显示|Show in folder|フォルダーに表示|Im Ordner anzeigen|Afficher dans le dossier
新建空白图片|New blank image|空の画像を作成|Leeres Bild erstellen|Nouvelle image vierge
从剪贴板新建|New from clipboard|クリップボードから作成|Neu aus Zwischenablage|Créer depuis le presse-papiers
从扫描仪获取|Import from scanner|スキャナーから取得|Vom Scanner importieren|Importer du scanner
文件属性|File properties|ファイルのプロパティ|Dateieigenschaften|Propriétés du fichier
重命名文件|Rename file|ファイル名を変更|Datei umbenennen|Renommer le fichier
将文件移入回收站|Move file to Recycle Bin|ごみ箱に移動|In den Papierkorb verschieben|Mettre à la corbeille
批量打印|Batch print|一括印刷|Stapeldruck|Impression par lot
工作区|Workspace|ワークスペース|Arbeitsbereich|Espace de travail
在新标签页中复制|Duplicate in new tab|新しいタブに複製|Tab duplizieren|Dupliquer dans un nouvel onglet
保存所有更改|Save all changes|変更をすべて保存|Alle Änderungen speichern|Enregistrer toutes les modifications
关闭标签页|Close tab|タブを閉じる|Tab schließen|Fermer l’onglet
新建绘图|New drawing|描画を新規作成|Neue Zeichnung|Nouveau dessin
捕获|Capture|キャプチャ|Aufnahme|Capture
捕捉|Capture|キャプチャ|Aufnahme|Capture
编辑器|Editor|エディター|Editor|Éditeur
剪贴板|Clipboard|クリップボード|Zwischenablage|Presse-papiers
自动保存|Autosave|自動保存|Automatisch speichern|Sauvegarde automatique
自动保存目录|Autosave folder|自動保存先|Autospeicherordner|Dossier de sauvegarde automatique
截图输出|Capture output|キャプチャ出力|Aufnahmeziel|Destination des captures
外部编辑器|External editor|外部エディター|Externer Editor|Éditeur externe
活动窗口|Active window|アクティブウィンドウ|Aktives Fenster|Fenêtre active
窗口截图|Window capture|ウィンドウキャプチャ|Fenster aufnehmen|Capturer une fenêtre
矩形区域|Rectangular region|矩形領域|Rechteckiger Bereich|Zone rectangulaire
矩形选区|Rectangular selection|矩形選択|Rechteckauswahl|Sélection rectangulaire
手绘区域|Freehand region|フリーハンド領域|Freihandbereich|Zone à main levée
手绘选区|Freehand selection|フリーハンド選択|Freihandauswahl|Sélection à main levée
固定大小区域|Fixed-size region|固定サイズ領域|Bereich fester Größe|Zone de taille fixe
固定区域|Fixed region|固定領域|Fester Bereich|Zone fixe
固定大小|Fixed size|固定サイズ|Feste Größe|Taille fixe
固定比例|Fixed ratio|固定比率|Festes Verhältnis|Proportions fixes
全屏截图|Full-screen capture|全画面キャプチャ|Vollbild aufnehmen|Capturer tout l’écran
全部屏幕|All screens|すべての画面|Alle Bildschirme|Tous les écrans
上次区域|Last region|前回の領域|Letzter Bereich|Dernière zone
滚动窗口|Scrolling window|スクロールウィンドウ|Scrollfenster|Fenêtre défilante
滚动截图|Scrolling capture|スクロールキャプチャ|Scrollaufnahme|Capture défilante
桌面贴图|Pin to desktop|デスクトップにピン留め|An Desktop anheften|Épingler au bureau
屏幕贴图|Pin to screen|画面にピン留め|Am Bildschirm anheften|Épingler à l’écran
截图取字|Capture text (OCR)|画面の文字を認識|Bildschirmtext erkennen|Reconnaître le texte à l’écran
截图翻译|Translate capture|画面を翻訳|Aufnahme übersetzen|Traduire la capture
延时秒数|Delay in seconds|遅延秒数|Verzögerung in Sekunden|Délai en secondes
定时自动截图|Timed capture|定期キャプチャ|Zeitgesteuerte Aufnahme|Capture programmée
屏幕录像|Screen recording|画面録画|Bildschirmaufnahme|Enregistrement d’écran
框选区域录像|Record selected region|選択領域を録画|Auswahl aufzeichnen|Enregistrer la zone sélectionnée
剪辑录像|Edit recording|録画を編集|Aufnahme bearbeiten|Monter la vidéo
工具|Tools|ツール|Werkzeuge|Outils
取色器|Color picker|スポイト|Farbpipette|Pipette
像素标尺|Pixel ruler|ピクセル定規|Pixellineal|Règle en pixels
放大镜|Magnifier|拡大鏡|Lupe|Loupe
十字线|Crosshair|十字線|Fadenkreuz|Réticule
聚光灯|Spotlight|スポットライト|Spotlicht|Projecteur
从剪贴板贴图|Pin from clipboard|クリップボードからピン留め|Aus Zwischenablage anheften|Épingler depuis le presse-papiers
矩形|Rectangle|長方形|Rechteck|Rectangle
裁剪|Crop|切り抜き|Zuschneiden|Rogner
剪切|Cut|切り取り|Ausschneiden|Couper
复制|Copy|コピー|Kopieren|Copier
粘贴|Paste|貼り付け|Einfügen|Coller
撤销|Undo|元に戻す|Rückgängig|Annuler l’action
重做|Redo|やり直す|Wiederholen|Rétablir
识别|OCR|文字認識|OCR|OCR
翻译|Translate|翻訳|Übersetzen|Traduire
模糊|Blur|ぼかし|Weichzeichnen|Flou
旋转|Rotate|回転|Drehen|Rotation
大小|Size|サイズ|Größe|Taille
放大|Zoom in|拡大|Vergrößern|Agrandir
缩小|Zoom out|縮小|Verkleinern|Réduire
实际大小|Actual size|原寸|Originalgröße|Taille réelle
适应窗口|Fit to window|ウィンドウに合わせる|An Fenster anpassen|Adapter à la fenêtre
适应宽度|Fit width|幅に合わせる|An Breite anpassen|Adapter à la largeur
打印|Print|印刷|Drucken|Imprimer
合并|Merge|結合|Zusammenfügen|Fusionner
贴图|Pin|ピン留め|Anheften|Épingler
简洁|Compact|簡易表示|Kompakt|Compact
固定到屏幕|Pin to screen|画面にピン留め|Am Bildschirm anheften|Épingler à l’écran
贴图在桌面|Pin image to desktop|画像をデスクトップに固定|Bild an Desktop anheften|Épingler l’image au bureau
导出 PDF|Export PDF|PDF を書き出す|PDF exportieren|Exporter en PDF
按页导出 PNG|Export pages as PNG|各ページを PNG に書き出す|Seiten als PNG exportieren|Exporter les pages en PNG
纵向拼图|Join vertically|縦に連結|Vertikal verbinden|Assembler verticalement
横向拼图|Join horizontally|横に連結|Horizontal verbinden|Assembler horizontalement
多图转 PDF|Images to PDF|画像を PDF に変換|Bilder als PDF|Images vers PDF
调整图片大小|Resize image|画像サイズを変更|Bildgröße ändern|Redimensionner l’image
顺时针旋转|Rotate clockwise|時計回りに回転|Im Uhrzeigersinn drehen|Rotation horaire
逆时针旋转|Rotate counterclockwise|反時計回りに回転|Gegen den Uhrzeigersinn drehen|Rotation antihoraire
旋转 180°|Rotate 180°|180° 回転|Um 180° drehen|Rotation de 180°
任意角度旋转|Rotate by angle|角度指定で回転|Frei drehen|Rotation libre
水平翻转|Flip horizontally|左右反転|Horizontal spiegeln|Retourner horizontalement
垂直翻转|Flip vertically|上下反転|Vertikal spiegeln|Retourner verticalement
Gemini 文字识别|Gemini OCR|Gemini 文字認識|Gemini-Texterkennung|OCR Gemini
Gemini 截图翻译|Translate capture with Gemini|Gemini で画面を翻訳|Aufnahme mit Gemini übersetzen|Traduire la capture avec Gemini
模糊 / 马赛克|Blur / pixelate|ぼかし／モザイク|Weichzeichnen / verpixeln|Flou / mosaïque
保存选区|Save selection|選択範囲を保存|Auswahl speichern|Enregistrer la sélection
移动|Move|移動|Verschieben|Déplacer
选择|Select|選択|Auswählen|Sélectionner
矩形选框|Rectangular marquee|長方形選択|Rechteckauswahl|Sélection rectangulaire
椭圆选框|Elliptical marquee|楕円形選択|Ellipsenauswahl|Sélection elliptique
单行选框|Single row|一行選択|Einzelne Zeile|Rangée unique
单列选框|Single column|一列選択|Einzelne Spalte|Colonne unique
套索|Lasso|なげなわ|Lasso|Lasso
多边形套索|Polygonal lasso|多角形選択|Polygonlasso|Lasso polygonal
磁性套索|Magnetic lasso|マグネット選択|Magnetisches Lasso|Lasso magnétique
魔棒|Magic wand|自動選択|Zauberstab|Baguette magique
对象选择|Object selection|オブジェクト選択|Objektauswahl|Sélection d’objet
快速选择|Quick selection|クイック選択|Schnellauswahl|Sélection rapide
橡皮|Eraser|消しゴム|Radierer|Gomme
背景橡皮|Background eraser|背景消しゴム|Hintergrundradierer|Gomme d’arrière-plan
魔术橡皮|Magic eraser|マジック消しゴム|Magischer Radierer|Gomme magique
铅笔|Pencil|鉛筆|Bleistift|Crayon
画笔|Brush|ブラシ|Pinsel|Pinceau
颜色替换|Color replacement|色の置き換え|Farbe ersetzen|Remplacement de couleur
混合画笔|Mixer brush|混合ブラシ|Mischpinsel|Pinceau mélangeur
仿制图章|Clone stamp|コピースタンプ|Kopierstempel|Tampon de duplication
图案图章|Pattern stamp|パターンスタンプ|Musterstempel|Tampon de motif
油漆桶|Paint bucket|塗りつぶし|Fülleimer|Pot de peinture
渐变|Gradient|グラデーション|Farbverlauf|Dégradé
锐化|Sharpen|シャープ|Schärfen|Netteté
涂抹|Smudge|指先|Verwischen|Doigt
减淡|Dodge|覆い焼き|Abwedeln|Densité –
加深|Burn|焼き込み|Nachbelichtung|Densité +
海绵|Sponge|スポンジ|Schwamm|Éponge
抓手|Hand|手のひら|Hand|Main
旋转视图|Rotate view|ビューを回転|Ansicht drehen|Rotation de la vue
文字|Text|文字|Text|Texte
曲线文字|Curved text|曲線文字|Gebogener Text|Texte courbe
箭头|Arrow|矢印|Pfeil|Flèche
实心箭头|Filled arrow|塗りつぶし矢印|Gefüllter Pfeil|Flèche pleine
空心箭头|Hollow arrow|中抜き矢印|Hohler Pfeil|Flèche creuse
开放箭头|Open arrow|開いた矢印|Offener Pfeil|Flèche ouverte
双向箭头|Double arrow|両矢印|Doppelpfeil|Flèche double
粗箭头|Block arrow|太矢印|Blockpfeil|Flèche épaisse
折线|Polyline|折れ線|Linienzug|Ligne brisée
普通折线|Polyline|折れ線|Linienzug|Ligne brisée
直角折线|Elbow connector|直角折れ線|Winkelverbinder|Connecteur coudé
三点半圆弧|Three-point arc|3 点円弧|Dreipunktbogen|Arc à trois points
直线|Line|直線|Linie|Ligne
尺寸线|Dimension line|寸法線|Maßlinie|Ligne de cote
气泡|Callout|吹き出し|Sprechblase|Bulle
圆角气泡|Rounded callout|角丸吹き出し|Runde Sprechblase|Bulle arrondie
方形气泡|Square callout|四角い吹き出し|Eckige Sprechblase|Bulle rectangulaire
椭圆气泡|Oval callout|楕円の吹き出し|Ovale Sprechblase|Bulle ovale
序号|Number|連番|Nummer|Numéro
椭圆|Ellipse|楕円|Ellipse|Ellipse
多边形|Polygon|多角形|Polygon|Polygone
五角星|Star|星形|Stern|Étoile
实心矩形|Filled rectangle|塗りつぶし長方形|Gefülltes Rechteck|Rectangle plein
实心椭圆|Filled ellipse|塗りつぶし楕円|Gefüllte Ellipse|Ellipse pleine
实心多边形|Filled polygon|塗りつぶし多角形|Gefülltes Polygon|Polygone plein
实心五角星|Filled star|塗りつぶし星形|Gefüllter Stern|Étoile pleine
三角形|Triangle|三角形|Dreieck|Triangle
菱形|Diamond|ひし形|Raute|Losange
六边形|Hexagon|六角形|Sechseck|Hexagone
颜色与光照|Color and lighting|色と光|Farbe und Licht|Couleur et éclairage
图像特效|Image effects|画像効果|Bildeffekte|Effets d’image
屏幕取色器|Screen eyedropper|画面スポイト|Bildschirmpipette|Pipette d’écran
图层|Layers|レイヤー|Ebenen|Calques
新增图层|Add layer|レイヤーを追加|Ebene hinzufügen|Ajouter un calque
复制图层|Duplicate layer|レイヤーを複製|Ebene duplizieren|Dupliquer le calque
删除图层|Delete layer|レイヤーを削除|Ebene löschen|Supprimer le calque
合并图层|Merge layers|レイヤーを結合|Ebenen vereinen|Fusionner les calques
填充|Fill|塗り|Füllung|Fond
透明度|Opacity|不透明度|Deckkraft|Opacité
不透明度|Opacity|不透明度|Deckkraft|Opacité
宽度|Width|幅|Breite|Largeur
高度|Height|高さ|Höhe|Hauteur
线宽|Line width|線幅|Linienbreite|Épaisseur
颜色|Color|色|Farbe|Couleur
线色|Stroke color|線の色|Linienfarbe|Couleur du trait
字体|Font|フォント|Schrift|Police
字号|Font size|文字サイズ|Schriftgröße|Corps
阴影|Shadow|影|Schatten|Ombre
外形|Shape|形状|Form|Forme
样式|Style|スタイル|Stil|Style
常用|General|一般|Allgemein|Général
端点|Endpoints|端点|Endpunkte|Extrémités
线条|Stroke|線|Linie|Trait
配色|Colors|配色|Farben|Couleurs
画布|Canvas|キャンバス|Leinwand|Zone de travail
边缘|Edges|境界|Kanten|Bords
背景|Background|背景|Hintergrund|Arrière-plan
前景色|Foreground color|描画色|Vordergrundfarbe|Premier plan
背景色|Background color|背景色|Hintergrundfarbe|Arrière-plan
小|Small|小|Klein|Petit
中|Medium|中|Mittel|Moyen
大|Large|大|Groß|Grand
位置|Location|場所|Ort|Emplacement
目录|Folder|フォルダー|Ordner|Dossier
类型|Type|種類|Typ|Type
文件名(&N)|File &name|ファイル名(&N)|Datei&name|&Nom du fichier
后退|Back|戻る|Zurück|Précédent
前进|Forward|進む|Vorwärts|Suivant
上一级目录|Parent folder|親フォルダー|Übergeordneter Ordner|Dossier parent
新建文件夹|New folder|新規フォルダー|Neuer Ordner|Nouveau dossier
列表视图|List view|一覧|Listenansicht|Vue en liste
详细视图|Details|詳細|Detailansicht|Vue détaillée
单击确认|Click to confirm|クリックで確定|Zum Bestätigen klicken|Cliquer pour confirmer
移动合并控件|Move to group controls|移動して部品をまとめる|Zum Gruppieren bewegen|Déplacer pour grouper les contrôles
菜单栏或标题栏选整窗|Point at the menu or title bar for the whole window|メニューまたはタイトルバーでウィンドウ全体を選択|Menü- oder Titelleiste für das ganze Fenster wählen|Viser la barre de menus ou de titre pour toute la fenêtre
框选区域|Select a region|範囲を選択|Bereich auswählen|Sélectionner une zone
松开贴到桌面|Release to pin to desktop|離してデスクトップに固定|Zum Anheften loslassen|Relâcher pour épingler au bureau
点击取色|Click to sample a color|クリックで色を採取|Klicken, um Farbe aufzunehmen|Cliquer pour prélever une couleur
点击放大此处|Click to magnify|クリックで拡大|Zum Vergrößern klicken|Cliquer pour agrandir
点击放置固定区域|Click to place the fixed region|クリックで固定領域を配置|Klicken, um Bereich zu platzieren|Cliquer pour placer la zone fixe
按住鼠标勾选轮廓|Hold and trace the outline|押したまま輪郭を描く|Gedrückt halten und Umriss zeichnen|Maintenir et tracer le contour
单击要滚动的窗口|Click the window to scroll|スクロールするウィンドウをクリック|Zu scrollendes Fenster anklicken|Cliquer sur la fenêtre à faire défiler
到底自动完成|Stops at the bottom|末尾で自動終了|Stoppt am unteren Rand|Arrêt en bas de page
框选文字|Select text|文字を囲む|Text auswählen|Sélectionner le texte
松开后识别原文|Release to recognize text|離して文字認識|Zum Erkennen loslassen|Relâcher pour reconnaître le texte
松开后翻译|Release to translate|離して翻訳|Zum Übersetzen loslassen|Relâcher pour traduire
拖动选择区域|Drag to select a region|ドラッグして範囲を選択|Ziehen, um Bereich auszuwählen|Faire glisser pour sélectionner une zone
Esc 取消|Esc to cancel|Esc でキャンセル|Esc zum Abbrechen|Échap pour annuler
发送到 {name}|Send to {name}|{name} に送る|An {name} senden|Envoyer vers {name}
按 {ratio} 拖动框选|Drag to select at {ratio}|{ratio} でドラッグして選択|Auswahl mit Verhältnis {ratio} ziehen|Tracer une sélection au format {ratio}
文件 {size}|File {size}|ファイル {size}|Datei {size}|Fichier {size}
模糊{value}|Blur {value}|ぼかし {value}|Weichz. {value}|Flou {value}
编辑 · {name}|Edit · {name}|編集 · {name}|Bearbeiten · {name}|Éditer · {name}
重启后生效|Applies after restarting FastCapture|再起動後に適用|Wirksam nach Neustart|Prend effet au redémarrage
像素数据 {size}|Pixels {size}|画素データ {size}|Pixeldaten {size}|Pixels {size}
未命名截图|Untitled capture|無題のキャプチャ|Unbenannte Aufnahme|Capture sans titre
保存当前图片的更改？|Save changes to this image?|この画像の変更を保存しますか？|Änderungen an diesem Bild speichern?|Enregistrer les modifications de cette image ?
保存并关闭|Save and close|保存して閉じる|Speichern und schließen|Enregistrer et fermer
打开图片到新标签|Open image in new tab|新しいタブで画像を開く|Bild in neuem Tab öffnen|Ouvrir l’image dans un nouvel onglet
关闭标签|Close tab|タブを閉じる|Tab schließen|Fermer l’onglet
拖动窗口|Drag window|ウィンドウをドラッグ|Fenster ziehen|Déplacer la fenêtre
拖动面板|Drag panel|パネルをドラッグ|Leiste ziehen|Déplacer la barre
交换前景色和填充色|Swap foreground and fill colors|描画色と塗りの色を交換|Vordergrund- und Füllfarbe tauschen|Permuter les couleurs de trait et de fond
单击屏幕像素设为前景色，Esc 取消|Click a pixel to set the foreground color. Esc cancels.|画素をクリックして描画色を設定。Esc でキャンセル|Pixel für Vordergrundfarbe anklicken. Esc bricht ab.|Cliquer sur un pixel pour définir le premier plan. Échap pour annuler.
拖动调整窗口大小|Drag to resize window|ドラッグでウィンドウサイズを変更|Zum Ändern der Fenstergröße ziehen|Faire glisser pour redimensionner la fenêtre
缩放截图工具条|Resize capture toolbar|キャプチャバーのサイズを変更|Aufnahmeleiste skalieren|Redimensionner la barre de capture
拖动缩放截图工具条|Drag to resize capture toolbar|ドラッグでバーのサイズを変更|Zum Skalieren der Aufnahmeleiste ziehen|Faire glisser pour redimensionner la barre
按此大小截图|Capture at this size|このサイズで撮影|In dieser Größe aufnehmen|Capturer à cette taille
按此比例框选|Select at this ratio|この比率で選択|In diesem Verhältnis auswählen|Sélectionner à ces proportions
水平排列|Horizontal|横向き|Horizontal|Horizontal
垂直排列|Vertical|縦向き|Vertikal|Vertical
放弃|Discard|破棄|Verwerfen|Abandonner
新建|New|新規|Neu|Nouveau
清除|Clear|消去|Leeren|Effacer
应用|Apply|適用|Anwenden|Appliquer
预览|Preview|プレビュー|Vorschau|Aperçu
返回浏览器|Return to browser|ブラウザーに戻る|Zurück zum Betrachter|Revenir à la visionneuse
浏览器菜单|Browser menu|ブラウザーメニュー|Betrachtermenü|Menu de la visionneuse
浏览工具|Browser tools|閲覧ツール|Betrachterwerkzeuge|Outils de navigation
复制标签页|Duplicate tab|タブを複製|Tab duplizieren|Dupliquer l’onglet
设置工作区|Configure workspace|ワークスペースを設定|Arbeitsbereich einrichten|Configurer l’espace de travail
关闭其他标签页|Close other tabs|他のタブを閉じる|Andere Tabs schließen|Fermer les autres onglets
关闭已保存的标签页|Close saved tabs|保存済みタブを閉じる|Gespeicherte Tabs schließen|Fermer les onglets enregistrés
关闭左侧|Close tabs to the left|左側のタブを閉じる|Linke Tabs schließen|Fermer les onglets à gauche
关闭右侧|Close tabs to the right|右側のタブを閉じる|Rechte Tabs schließen|Fermer les onglets à droite
关闭本工作区全部|Close all tabs in workspace|このワークスペースのタブを閉じる|Alle Tabs im Arbeitsbereich schließen|Fermer tous les onglets de cet espace
截图并打开编辑器|Capture and edit|キャプチャして編集|Aufnehmen und bearbeiten|Capturer et modifier
最小化|Minimize|最小化|Minimieren|Réduire
最大化|Maximize|最大化|Maximieren|Agrandir
还原|Restore|元に戻す|Wiederherstellen|Restaurer
旋转或翻转|Rotate or flip|回転・反転|Drehen oder spiegeln|Rotation ou retournement
旋转角度|Rotation angle|回転角度|Drehwinkel|Angle de rotation
裁去空角|Crop empty corners|余白を切り抜く|Leere Ecken abschneiden|Rogner les coins vides
九宫格|Rule-of-thirds grid|三分割グリッド|Drittelraster|Grille des tiers
调整大小|Resize|サイズ変更|Größe ändern|Redimensionner
保持宽高比例|Keep aspect ratio|縦横比を保持|Seitenverhältnis beibehalten|Conserver les proportions
消除锯齿|Anti-alias|アンチエイリアス|Kantenglättung|Anticrénelage
圆角弧度|Corner radius|角の丸み|Eckenradius|Rayon des angles
圆角|Corners|角の丸み|Rundung|Arrondi
等比缩放|Scale proportionally|縦横比を保って拡縮|Proportional skalieren|Redimensionner proportionnellement
选区|Selection|選択範囲|Auswahl|Sélection
全选|Select all|すべて選択|Alles auswählen|Tout sélectionner
反选|Invert selection|選択範囲を反転|Auswahl umkehren|Inverser la sélection
取消选区|Deselect|選択解除|Auswahl aufheben|Désélectionner
裁剪到选区|Crop to selection|選択範囲で切り抜き|Auf Auswahl zuschneiden|Rogner à la sélection
缩放到选区|Zoom to selection|選択範囲を拡大|Auswahl einpassen|Agrandir la sélection
填充颜色|Fill color|塗りの色|Füllfarbe|Couleur de fond
前景颜色|Foreground color|描画色|Vordergrundfarbe|Couleur de premier plan
图层不透明度|Layer opacity|レイヤーの不透明度|Ebenendeckkraft|Opacité du calque
图层填充|Layer fill|レイヤーの塗り|Ebenenfüllung|Fond du calque
置于顶层|Bring to front|最前面へ|Ganz nach vorne|Mettre au premier plan
置于底层|Send to back|最背面へ|Ganz nach hinten|Mettre à l’arrière-plan
参数分组|Parameter groups|パラメーターグループ|Parametergruppen|Groupes de paramètres
选择参数分组|Choose parameter group|パラメーターグループを選択|Parametergruppe wählen|Choisir un groupe de paramètres
标注工具|Annotation tools|注釈ツール|Anmerkungswerkzeuge|Outils d’annotation
标注文字|Annotation text|注釈テキスト|Anmerkungstext|Texte d’annotation
图层透明度|Layer opacity|レイヤーの不透明度|Ebenendeckkraft|Opacité du calque
扩展|Expand|拡張|Erweitern|Agrandir
起始字母|Starting letter|開始文字|Anfangsbuchstabe|Lettre initiale
填色|Fill color|塗り色|Füllfarbe|Couleur de remplissage
重置容差|Reset tolerance|許容値をリセット|Toleranz zurücksetzen|Réinitialiser la tolérance
重置阴影|Reset shadow|影をリセット|Schatten zurücksetzen|Réinitialiser l’ombre
原位粘贴|Paste in place|同じ位置に貼り付け|An Originalposition einfügen|Coller sur place
合并复制|Copy merged|結合してコピー|Zusammengefügt kopieren|Copier avec fusion
双箭头|Double arrow|両矢印|Doppelpfeil|Flèche double
圆角矩形|Rounded rectangle|角丸長方形|Abgerundetes Rechteck|Rectangle arrondi
曲线|Curve|曲線|Kurve|Courbe
直角线|Elbow line|直角線|Winkellinie|Ligne coudée
马赛克|Pixelate|モザイク|Verpixeln|Mosaïque
图像调整|Image adjustments|画像調整|Bildkorrekturen|Réglages de l’image
调整颜色|Adjust color|色を調整|Farbe anpassen|Régler la couleur
调整光照|Adjust lighting|光を調整|Beleuchtung anpassen|Régler l’éclairage
背景色转透明|Make background transparent|背景色を透明にする|Hintergrund transparent machen|Rendre le fond transparent
统计颜色|Count colors|色数を数える|Farben zählen|Compter les couleurs
灰度|Grayscale|グレースケール|Graustufen|Niveaux de gris
负片|Negative|ネガ|Negativ|Négatif
怀旧棕褐色|Sepia|セピア|Sepia|Sépia
油画|Oil painting|油彩|Ölgemälde|Peinture à l’huile
素描|Sketch|スケッチ|Skizze|Croquis
锐化 / USM|Sharpen / unsharp mask|シャープ／アンシャープマスク|Schärfen / Unscharf maskieren|Netteté / masque flou
倒影|Reflection|反射|Spiegelung|Reflet
边缘效果与水印|Borders and watermark|境界効果と透かし|Ränder und Wasserzeichen|Bords et filigrane
选择图片|Select image|画像を選択|Bild auswählen|Sélectionner une image
打开图片或 PDF|Open image or PDF|画像または PDF を開く|Bild oder PDF öffnen|Ouvrir une image ou un PDF
无法打开文件|Unable to open file|ファイルを開けません|Datei lässt sich nicht öffnen|Impossible d’ouvrir le fichier
截图失败|Capture failed|キャプチャに失敗|Aufnahme fehlgeschlagen|Échec de la capture
打开失败|Open failed|開けません|Öffnen fehlgeschlagen|Échec de l’ouverture
编辑失败|Edit failed|編集に失敗|Bearbeiten fehlgeschlagen|Échec de la modification
保存失败|Save failed|保存に失敗|Speichern fehlgeschlagen|Échec de l’enregistrement
导出失败|Export failed|書き出しに失敗|Export fehlgeschlagen|Échec de l’exportation
输出失败|Output failed|出力に失敗|Ausgabe fehlgeschlagen|Échec de la sortie
处理失败|Operation failed|処理に失敗|Vorgang fehlgeschlagen|Échec du traitement
打印失败|Print failed|印刷に失敗|Drucken fehlgeschlagen|Échec de l’impression
重试|Retry|再試行|Erneut versuchen|Réessayer
应用到文档|Apply to document|文書に適用|Auf Dokument anwenden|Appliquer au document
PDF 页码|PDF page number|PDF ページ番号|PDF-Seitennummer|Numéro de page PDF
PDF 编辑页码|PDF page to edit|編集する PDF ページ|Zu bearbeitende PDF-Seite|Page PDF à modifier
保存 PDF 文档|Save PDF document|PDF 文書を保存|PDF-Dokument speichern|Enregistrer le document PDF
导出 PNG|Export PNG|PNG を書き出す|PNG exportieren|Exporter en PNG
导出 Word|Export Word|Word に書き出す|Word exportieren|Exporter vers Word
导出可编辑 Word|Export editable Word file|編集可能な Word に書き出す|Editierbare Word-Datei exportieren|Exporter un document Word modifiable
当前页|Current page|現在のページ|Aktuelle Seite|Page actuelle
全部页|All pages|すべてのページ|Alle Seiten|Toutes les pages
页码范围|Page range|ページ範囲|Seitenbereich|Plage de pages
插入 PDF 或图片|Insert PDF or image|PDF または画像を挿入|PDF oder Bild einfügen|Insérer un PDF ou une image
无法应用 PDF 修改|Unable to apply PDF changes|PDF の変更を適用できません|PDF-Änderungen nicht übernehmbar|Impossible d’appliquer les modifications PDF
屏幕录像机|Screen recorder|画面レコーダー|Bildschirmrekorder|Enregistreur d’écran
系统声音|System audio|システム音声|Systemton|Son du système
麦克风|Microphone|マイク|Mikrofon|Microphone
叠加摄像头|Camera overlay|カメラを重ねる|Kamera einblenden|Incruster la caméra
摄像头设备|Camera device|カメラデバイス|Kamera|Caméra
未找到摄像头|No camera found|カメラが見つかりません|Keine Kamera gefunden|Aucune caméra détectée
帧率|Frame rate|フレームレート|Bildrate|Fréquence d’images
已录制时长|Recording time|録画時間|Aufnahmedauer|Durée enregistrée
录像默认保存目录|Recording folder|録画の保存先|Aufnahmeordner|Dossier des enregistrements
保存录屏|Save recording|録画を保存|Aufnahme speichern|Enregistrer la vidéo
编辑录像|Edit recording|録画を編集|Aufnahme bearbeiten|Monter la vidéo
选择录像|Select recording|録画を選択|Aufnahme wählen|Choisir un enregistrement
开始|Start|開始|Starten|Démarrer
停止|Stop|停止|Stoppen|Arrêter
暂停|Pause|一時停止|Pause|Pause
继续|Resume|再開|Fortsetzen|Reprendre
播放|Play|再生|Abspielen|Lire
导出静音|Mute audio|音声を除く|Ohne Ton|Exporter sans son
导出片段|Export clip|クリップを書き出す|Clip exportieren|Exporter l’extrait
保存片段|Save clip|クリップを保存|Clip speichern|Enregistrer l’extrait
关闭贴图|Close pin|ピン留めを閉じる|Angeheftetes Bild schließen|Fermer l’image épinglée
复制图片|Copy image|画像をコピー|Bild kopieren|Copier l’image
恢复此项默认|Reset this shortcut|この項目をリセット|Dieses Kürzel zurücksetzen|Rétablir ce raccourci
按下新快捷键|Press new shortcut|新しいショートカットキーを押す|Neues Kürzel drücken|Saisir le nouveau raccourci
图片与工程|Images and projects|画像とプロジェクト|Bilder und Projekte|Images et projets
图片、PDF 与工程|Images, PDFs and projects|画像、PDF、プロジェクト|Bilder, PDFs und Projekte|Images, PDF et projets
所有文件|All files|すべてのファイル|Alle Dateien|Tous les fichiers
向下合并|Merge down|下のレイヤーと結合|Nach unten vereinen|Fusionner vers le bas
上移一层|Move layer up|レイヤーを上へ|Ebene nach oben|Monter le calque
下移一层|Move layer down|レイヤーを下へ|Ebene nach unten|Descendre le calque
上一组工具|Previous tools|前のツール|Vorherige Werkzeuge|Outils précédents
下一组工具|Next tools|次のツール|Nächste Werkzeuge|Outils suivants
切换到明亮模式|Switch to light mode|ライトモードに切り替え|Zum hellen Modus wechseln|Passer au mode clair
切换到黑暗模式|Switch to dark mode|ダークモードに切り替え|Zum dunklen Modus wechseln|Passer au mode sombre
每屏显示 {n} 页|Show {n} pages per view|一画面に {n} ページを表示|{n} Seiten pro Ansicht|Afficher {n} pages par vue
文件大小：{size}|File size: {size}|ファイルサイズ：{size}|Dateigröße: {size}|Taille du fichier : {size}
显示鼠标指针|Show pointer|ポインターを表示|Mauszeiger anzeigen|Afficher le pointeur
保存目录|Save folder|保存先|Speicherordner|Dossier de sauvegarde
录制|Record|録画|Aufnehmen|Enregistrer
停止并保存|Stop and save|停止して保存|Stoppen und speichern|Arrêter et enregistrer
选项|Options|オプション|Optionen|Options
保存打印文件|Save print output|印刷ファイルを保存|Druckdatei speichern|Enregistrer l’impression
逐份打印|Collate|部単位で印刷|Sortieren|Assembler
图像|Image|画像|Bild|Image
页面|Page|ページ|Seite|Page
全屏|Full screen|全画面|Vollbild|Plein écran
应用到当前页|Apply to current page|現在のページに適用|Auf aktuelle Seite anwenden|Appliquer à la page actuelle
建议|Suggestions|候補|Vorschläge|Suggestions
输出|Output|出力|Ausgabe|Sortie
选择水印图片|Choose watermark image|透かし画像を選択|Wasserzeichenbild wählen|Choisir une image de filigrane
保存当前页工程|Save current page project|現在のページのプロジェクトを保存|Projekt der aktuellen Seite speichern|Enregistrer le projet de la page
页码无效|Invalid page number|無効なページ番号|Ungültige Seitennummer|Numéro de page non valide
图片过大|Image too large|画像が大きすぎます|Bild zu groß|Image trop grande
注册失败|Registration failed|登録に失敗|Registrierung fehlgeschlagen|Échec de l’enregistrement
无法写入剪贴板，请重试。|Unable to write to the clipboard. Try again.|クリップボードに書き込めません。再試行してください。|Schreiben in die Zwischenablage fehlgeschlagen. Bitte erneut versuchen.|Impossible d’écrire dans le presse-papiers. Réessayez.
保存绘图更改？|Save drawing changes?|描画の変更を保存しますか？|Änderungen an der Zeichnung speichern?|Enregistrer les modifications du dessin ?
是|Yes|はい|Ja|Oui
否|No|いいえ|Nein|Non
旋转 / 翻转|Rotate / flip|回転・反転|Drehen / Spiegeln|Rotation / retournement
新建 PDF|New PDF|新規 PDF|Neues PDF|Nouveau PDF
选择编辑器|Choose editor|エディターを選択|Editor auswählen|Choisir un éditeur
编辑器操作|Editor controls|エディター操作|Editorbedienung|Commandes de l’éditeur
特效|Effects|効果|Effekte|Effets
全局快捷键未注册|Global shortcut unavailable|グローバルショートカットが未登録|Globales Tastenkürzel nicht verfügbar|Raccourci global indisponible
PDF 编辑失败|PDF editing failed|PDF の編集に失敗|PDF-Bearbeitung fehlgeschlagen|Échec de la modification PDF
PDF 保存失败|Could not save PDF|PDF を保存できません|PDF konnte nicht gespeichert werden|Impossible d’enregistrer le PDF
无法打开页面|Unable to open page|ページを開けません|Seite lässt sich nicht öffnen|Impossible d’ouvrir la page
PDF 编辑|Edit PDF|PDF を編集|PDF bearbeiten|Modifier le PDF
倒计时|Countdown|カウントダウン|Countdown|Compte à rebours
停止定时自动截图|Stop timed capture|定期キャプチャを停止|Zeitgesteuerte Aufnahme stoppen|Arrêter la capture programmée
稿纸|Paper|用紙|Papier|Papier
绘图|Drawing|描画|Zeichnen|Dessin
窗口|Window|ウィンドウ|Fenster|Fenêtre
请先应用或取消正在编辑的 PDF。|Apply or cancel your PDF edits first.|先に PDF の編集を適用またはキャンセルしてください。|PDF-Änderungen zuerst übernehmen oder verwerfen.|Appliquez ou annulez d’abord les modifications du PDF.
发送页面进行 OCR|Send page for OCR|ページを文字認識に送信|Seite zur Texterkennung senden|Envoyer la page pour reconnaissance
校对 Word 内容|Review Word content|Word の内容を校正|Word-Inhalt prüfen|Relire le contenu Word
附上该页原图|Include original page image|元のページ画像を添付|Originalseitenbild beifügen|Joindre l’image de la page
包含浏览器中的图像调整|Include image adjustments|ブラウザーでの画像調整を含む|Bildanpassungen übernehmen|Inclure les réglages de l’image
例如 1-3,5|For example: 1-3,5|例：1-3,5|Beispiel: 1-3,5|Exemple : 1-3,5
边框|Border|枠線|Rahmen|Bordure
亮度|Brightness|明るさ|Helligkeit|Luminosité
对比度|Contrast|コントラスト|Kontrast|Contraste
饱和度|Saturation|彩度|Sättigung|Saturation
色相|Hue|色相|Farbton|Teinte
角度|Angle|角度|Winkel|Angle
半径|Radius|半径|Radius|Rayon
羽化|Feather|ぼかし半径|Weiche Kante|Contour progressif
强度|Strength|強さ|Stärke|Intensité
容差|Tolerance|許容値|Toleranz|Tolérance
开始录制|Start recording|録画を開始|Aufnahme starten|Démarrer l’enregistrement
纵向|Vertical|縦向き|Vertikal|Vertical
横向|Horizontal|横向き|Horizontal|Horizontal
切换|Switch|切り替え|Wechseln|Basculer
上移|Move up|上へ|Nach oben|Monter
下移|Move down|下へ|Nach unten|Descendre
确定删除？|Confirm deletion?|削除しますか？|Löschen bestätigen?|Confirmer la suppression ?
格式|Format|形式|Format|Format
速度|Speed|速度|Geschwindigkeit|Vitesse
横向工具条|Horizontal toolbar|横ツールバー|Horizontale Leiste|Barre horizontale
纵向工具条|Vertical toolbar|縦ツールバー|Vertikale Leiste|Barre verticale
水平|Horizontal|水平|Horizontal|Horizontal
垂直|Vertical|垂直|Vertikal|Vertical
所有页面|All pages|すべてのページ|Alle Seiten|Toutes les pages
删除页面|Delete page|ページを削除|Seite löschen|Supprimer la page
上传当前图片|Upload current image|現在の画像をアップロード|Aktuelles Bild hochladen|Téléverser l’image
智能改图|AI image editing|AI 画像編集|KI-Bildbearbeitung|Retouche d’image par IA
设置工作区名称|Workspace name|ワークスペース名|Arbeitsbereichsname|Nom de l’espace
设置选区位置和尺寸|Set selection position and size|選択範囲の位置とサイズを設定|Auswahlposition und -größe festlegen|Position et dimensions de la sélection
选择水印|Choose watermark|透かしを選択|Wasserzeichen wählen|Choisir le filigrane
填充色|Fill color|塗り色|Füllfarbe|Couleur de fond
轮廓色|Outline color|輪郭色|Konturfarbe|Couleur du contour
黑色|Black|黒|Schwarz|Noir
白色|White|白|Weiß|Blanc
底色|Background color|地色|Grundfarbe|Couleur de fond
数字色|Number color|数字の色|Ziffernfarbe|Couleur des chiffres
边框色|Border color|枠線色|Rahmenfarbe|Couleur de bordure
边框颜色|Border color|枠線色|Rahmenfarbe|Couleur de bordure
边框宽度|Border width|枠線幅|Rahmenbreite|Largeur de bordure
起点|Start point|始点|Startpunkt|Départ
终点|End point|終点|Endpunkt|Arrivée
箭头长度 %|Head length %|矢じりの長さ %|Spitzenlänge %|Longueur de pointe %
箭头宽度 %|Head width %|矢じりの幅 %|Spitzenbreite %|Largeur de pointe %
箭杆占宽 %|Shaft width %|矢の軸幅 %|Schaftbreite %|Largeur de tige %
端点大小|Tip size|端点サイズ|Endpunktgröße|Taille des extrémités
线型|Line style|線種|Linienart|Style de trait
实线|Solid line|実線|Durchgehend|Trait plein
虚线|Dashed line|破線|Gestrichelt|Tirets
点线|Dotted line|点線|Gepunktet|Pointillés
点划线|Dash-dot|一点鎖線|Strichpunkt|Tiret-point
双点划线|Dash-dot-dot|二点鎖線|Strich-Doppelpunkt|Tiret-deux points
外描边|Outer stroke|外側の縁取り|Außenkontur|Contour externe
平滑|Smooth|滑らか|Glätten|Lisser
闭合|Close path|パスを閉じる|Pfad schließen|Fermer le tracé
水平偏移|Horizontal offset|水平オフセット|Horizontalversatz|Décalage horizontal
垂直偏移|Vertical offset|垂直オフセット|Vertikalversatz|Décalage vertical
阴影模糊|Shadow blur|影のぼかし|Schattenunschärfe|Flou de l’ombre
阴影深度 %|Shadow depth %|影の濃さ %|Schattentiefe %|Intensité de l’ombre %
编号外形|Number shape|番号の形|Nummernform|Forme du numéro
编号大小|Number size|番号サイズ|Nummerngröße|Taille du numéro
圆形|Circle|円|Kreis|Cercle
方形|Square|正方形|Quadrat|Carré
圆角方形|Rounded square|角丸正方形|Rundes Quadrat|Carré arrondi
无底框|No frame|枠なし|Ohne Rahmen|Sans cadre
编号|Numbering|番号|Nummerierung|Numérotation
行距|Line spacing|行間|Zeilenabstand|Interligne
顶端对齐|Align top|上揃え|Oben ausrichten|Aligner en haut
圆角边框|Rounded border|角丸の枠|Runder Rahmen|Bordure arrondie
文本框底色|Text box background|テキスト枠の背景|Textfeld-Hintergrund|Fond du bloc de texte
文字描边宽度|Text outline width|文字の縁幅|Textkonturbreite|Épaisseur du contour du texte
区域形状|Region shape|領域の形|Bereichsform|Forme de zone
选区形状|Selection shape|選択形状|Auswahlform|Forme de sélection
平滑模糊|Smooth blur|滑らかなぼかし|Weicher Filter|Flou doux
自由手绘|Freehand|フリーハンド|Freihand|Main levée
无|None|なし|Keine|Aucun
默认|Default|既定|Standard|Par défaut
透明|Transparent|透明|Transparent|Transparent
指定颜色|Selected color|指定色|Gewählte Farbe|Couleur choisie
圆点|Dot|点|Punkt|Point
方块|Square|四角|Quadrat|Carré
空心圆|Hollow circle|中抜き円|Leerer Kreis|Cercle creux
竖线|Vertical line|縦線|Senkrechte|Trait vertical
笔尖|Brush tip|ブラシ先端|Pinselspitze|Pointe du pinceau
圆头|Round tip|丸型|Rund|Bout rond
平头|Flat tip|平型|Flach|Bout plat
排版|Layout|組版|Satz|Mise en page
显示|Show|表示|Anzeigen|Afficher
图案|Pattern|パターン|Muster|Motif
排除|Exclude|除外|Ausschließen|Exclure
相交|Intersect|交差|Schnittmenge|Intersection
选择模式|Selection mode|選択モード|Auswahlmodus|Mode de sélection
抗锯齿|Anti-alias|アンチエイリアス|Kantenglättung|Anticrénelage
图层可见性|Layer visibility|レイヤーの表示|Ebenensichtbarkeit|Visibilité du calque
工作区设置|Workspace settings|ワークスペース設定|Arbeitsbereich einrichten|Réglages de l’espace
名称|Name|名前|Name|Nom
未保存截图|Unsaved capture|未保存のキャプチャ|Ungespeicherte Aufnahme|Capture non enregistrée
图片|Image|画像|Bild|Image
图片大小|Image size|画像サイズ|Bildgröße|Taille de l’image
第 {n}/{total} 层 · {layer}|Layer {n}/{total} · {layer}|レイヤー {n}/{total} · {layer}|Ebene {n}/{total} · {layer}|Calque {n}/{total} · {layer}
Enter 换行|Enter for a new line|Enter で改行|Enter für neue Zeile|Entrée pour une nouvelle ligne
Ctrl+Enter 或点击画布完成|Ctrl+Enter or click the canvas to finish|Ctrl+Enter またはキャンバスをクリックして完了|Mit Strg+Enter oder Klick auf die Leinwand abschließen|Ctrl+Entrée ou clic sur l’image pour terminer
拖动选区框或对象，右键拖动画布；Ctrl＋拖动复制选区。|Drag the selection or object. Right-drag to pan. Ctrl-drag to copy.|選択範囲や対象をドラッグ。右ドラッグで移動、Ctrl＋ドラッグでコピー。|Auswahl oder Objekt ziehen. Rechts ziehen zum Schwenken, Strg+Ziehen zum Kopieren.|Glissez la sélection ou l’objet. Glissez avec le bouton droit pour déplacer la vue, avec Ctrl pour copier.
按住并拖动绘制。Ctrl＋滚轮缩放。|Drag to draw. Ctrl+wheel to zoom.|ドラッグして描画。Ctrl＋ホイールでズーム。|Zum Zeichnen ziehen. Strg+Mausrad zum Zoomen.|Glissez pour dessiner. Ctrl+molette pour zoomer.
点击放置连续编号。|Click to place successive numbers.|クリックして連番を配置。|Klicken, um fortlaufende Nummern zu setzen.|Cliquez pour placer des numéros successifs.
单击画布定位，然后输入文字。|Click the canvas, then type.|キャンバスをクリックして文字を入力。|Auf die Leinwand klicken und Text eingeben.|Cliquez sur l’image et saisissez le texte.
点击放置文字气泡。|Click to place a callout.|クリックして吹き出しを配置。|Klicken, um eine Sprechblase zu setzen.|Cliquez pour placer une bulle.
点击放置椭圆文字气泡。|Click to place an oval callout.|クリックして楕円の吹き出しを配置。|Klicken, um eine ovale Sprechblase zu setzen.|Cliquez pour placer une bulle ovale.
依次单击顶点，点击起点、双击末点或按 Enter 闭合多边形。|Click each vertex. Click the start, double-click the end or press Enter to close.|頂点を順にクリック。始点をクリック、終点をダブルクリック、または Enter で閉じます。|Eckpunkte anklicken. Mit Klick auf den Start, Doppelklick am Ende oder Enter schließen.|Cliquez sur chaque sommet. Cliquez sur le départ, double-cliquez à la fin ou appuyez sur Entrée pour fermer.
逐点单击，双击或按 Enter 完成折线。|Click to add points. Double-click or press Enter to finish.|クリックで点を追加。ダブルクリックか Enter で完了。|Punkte anklicken. Doppelklick oder Enter zum Abschließen.|Cliquez pour ajouter des points. Double-cliquez ou appuyez sur Entrée pour terminer.
依次单击起点、弧顶、终点。拖动控制点调整弧线。|Click the start, apex and end. Drag the handles to adjust the arc.|始点、頂点、終点をクリック。ハンドルで弧を調整。|Anfang, Scheitel und Ende anklicken. Kurve an den Griffen anpassen.|Cliquez sur le départ, le sommet et la fin. Ajustez l’arc avec les poignées.
拖动建立选区。|Drag to create a selection.|ドラッグして選択範囲を作成。|Ziehen, um einen Bereich auszuwählen.|Glissez pour créer une sélection.
在当前图层拖动画笔。|Drag to paint on the current layer.|現在のレイヤーをドラッグして描画。|Auf der aktuellen Ebene ziehen und malen.|Glissez pour peindre sur le calque actif.
Alt + 单击取样，再拖动仿制。|Alt-click to sample, then drag to clone.|Alt＋クリックで採取し、ドラッグで複製。|Alt+Klick zum Aufnehmen, dann zum Klonen ziehen.|Alt+clic pour échantillonner, puis glissez pour cloner.
使用参数栏选定的图案绘制。|Paint with the pattern in the options bar.|オプションバーのパターンで描画。|Mit dem Muster aus der Optionsleiste malen.|Peignez avec le motif choisi dans la barre d’options.
单击添加顶点，双击或回车闭合。|Click to add a vertex. Double-click or press Enter to close.|クリックで頂点を追加。ダブルクリックか Enter で閉じます。|Klicken für Eckpunkte. Doppelklick oder Enter zum Schließen.|Cliquez pour ajouter un sommet. Double-cliquez ou appuyez sur Entrée pour fermer.
单击开始并沿边缘移动，单击固定，双击或回车闭合。|Click to start and follow the edge. Click to anchor. Double-click or press Enter to close.|クリックして輪郭に沿い、クリックで固定。ダブルクリックか Enter で閉じます。|Start anklicken und der Kante folgen. Klicken zum Fixieren, Doppelklick oder Enter zum Schließen.|Cliquez pour commencer et suivez le bord. Cliquez pour ancrer, double-cliquez ou appuyez sur Entrée pour fermer.
拖框包围目标，或单击目标进行识别。|Drag around the object or click it to select.|対象を囲むかクリックして選択。|Objekt umrahmen oder zur Auswahl anklicken.|Entourez l’objet ou cliquez dessus pour le sélectionner.
单击相近颜色的连通区域。|Click to select connected pixels of a similar color.|クリックして近い色の連続領域を選択。|Klicken, um angrenzende ähnliche Farben auszuwählen.|Cliquez pour sélectionner les pixels voisins de couleur proche.
拖动画笔选取目标。|Brush over the object to select it.|対象をなぞって選択。|Zum Auswählen über das Objekt streichen.|Peignez sur l’objet pour le sélectionner.
拖动建立裁剪框，回车或双击应用，Esc 取消。|Drag a crop box. Enter or double-click applies it. Esc cancels.|ドラッグで枠を作成。Enter またはダブルクリックで適用、Esc でキャンセル。|Zuschneiderahmen ziehen. Enter oder Doppelklick zum Übernehmen, Esc zum Abbrechen.|Tracez le cadre. Entrée ou double-clic pour appliquer, Échap pour annuler.
拖动旋转视图，双击工具按钮复位。|Drag to rotate the view. Double-click the tool to reset.|ドラッグでビューを回転。ツールをダブルクリックしてリセット。|Ansicht durch Ziehen drehen. Doppelklick auf das Werkzeug zum Zurücksetzen.|Glissez pour pivoter la vue. Double-cliquez sur l’outil pour la réinitialiser.
拖动画布。|Drag to pan the canvas.|ドラッグしてキャンバスを移動。|Ziehen, um die Leinwand zu verschieben.|Glissez pour déplacer la vue.
从起点拖向终点绘制渐变。|Drag from start to end to draw a gradient.|始点から終点へドラッグしてグラデーションを描画。|Vom Start zum Ende ziehen, um einen Verlauf zu zeichnen.|Glissez du départ à la fin pour créer un dégradé.
单击填充连通区域。|Click to fill a connected area.|クリックして連続領域を塗りつぶす。|Klicken, um einen zusammenhängenden Bereich zu füllen.|Cliquez pour remplir une zone contiguë.
梯形|Trapezoid|台形|Trapez|Trapèze
五边形|Pentagon|五角形|Fünfeck|Pentagone
椭圆选区|Elliptical selection|楕円選択|Ellipsenauswahl|Sélection elliptique
多边形选区|Polygon selection|多角形選択|Polygonauswahl|Sélection polygonale
自由多边形|Free polygon|自由多角形|Freies Polygon|Polygone libre
圆角矩形选区|Rounded rectangular selection|角丸長方形選択|Abgerundete Rechteckauswahl|Sélection rectangulaire arrondie
自由手绘选区|Freehand selection|フリーハンド選択|Freihandauswahl|Sélection à main levée
移动到工作区|Move to workspace|ワークスペースに移動|In Arbeitsbereich verschieben|Déplacer vers l’espace de travail
复制到工作区|Copy to workspace|ワークスペースにコピー|In Arbeitsbereich kopieren|Copier vers l’espace de travail
显示比例|Zoom level|表示倍率|Zoomstufe|Niveau de zoom
选区操作|Selection actions|選択範囲の操作|Auswahlaktionen|Actions de sélection
发送图像|Send image|画像を送信|Bild senden|Envoyer l’image
识别与翻译|OCR and translation|文字認識と翻訳|Texterkennung und Übersetzung|Reconnaissance et traduction
大小与旋转|Size and rotation|サイズと回転|Größe und Drehung|Dimensions et rotation
选区统计|Selection statistics|選択範囲の統計|Auswahlstatistik|Statistiques de la sélection
添加题注|Add caption|キャプションを追加|Beschriftung hinzufügen|Ajouter une légende
删除选区内容|Delete selected content|選択内容を削除|Auswahlinhalt löschen|Supprimer le contenu sélectionné
向右旋转 90°|Rotate right 90°|右に 90° 回転|90° nach rechts drehen|Pivoter de 90° à droite
向左旋转 90°|Rotate left 90°|左に 90° 回転|90° nach links drehen|Pivoter de 90° à gauche
添加日期时间戳|Add date and time stamp|日時を追加|Zeitstempel hinzufügen|Ajouter la date et l’heure
将选区复制为独立对象|Copy selection as an object|選択範囲をオブジェクトとして複製|Auswahl als Objekt kopieren|Copier la sélection comme objet
页面管理与对象编辑|Manage pages and edit objects|ページ管理とオブジェクト編集|Seiten verwalten und Objekte bearbeiten|Gérer les pages et modifier les objets
上传到 FTP / FTPS|Upload via FTP / FTPS|FTP / FTPS でアップロード|Per FTP / FTPS hochladen|Téléverser par FTP / FTPS
未知|Unknown|不明|Unbekannt|Inconnu
未保存|Unsaved|未保存|Ungespeichert|Non enregistré
保存这份 PDF 所有已修改页面和内容？|Save all changes to this PDF?|この PDF の変更をすべて保存しますか？|Alle Änderungen an dieser PDF speichern?|Enregistrer toutes les modifications de ce PDF ?
缩放|Zoom|ズーム|Zoom|Zoom
子工具|Tool variants|サブツール|Werkzeugvarianten|Variantes d’outil
任意角度|Custom angle|任意の角度|Beliebiger Winkel|Angle libre
选择颜色|Choose color|色を選択|Farbe auswählen|Choisir une couleur
保存对 {name} 的更改？|Save changes to {name}?|{name} の変更を保存しますか？|Änderungen an {name} speichern?|Enregistrer les modifications de {name} ?
横向排列|Horizontal layout|横向きに配置|Horizontal anordnen|Disposition horizontale
竖向排列|Vertical layout|縦向きに配置|Vertikal anordnen|Disposition verticale
等待秒数|Delay in seconds|待機時間（秒）|Wartezeit in Sekunden|Délai en secondes
延时截图|Delayed capture|遅延キャプチャ|Verzögerte Aufnahme|Capture différée
剪贴板中没有图片|No image in clipboard|クリップボードに画像がありません|Kein Bild in der Zwischenablage|Aucune image dans le presse-papiers
颜色已复制|Color copied|色をコピーしました|Farbe kopiert|Couleur copiée
无法更改开机启动|Unable to change startup setting|自動起動設定を変更できません|Autostart-Einstellung nicht änderbar|Impossible de modifier le démarrage automatique
截图并打开编辑器 (Q)|Capture and edit (Q)|キャプチャして編集 (Q)|Aufnehmen und bearbeiten (Q)|Capturer et modifier (Q)
点右上角切换工具|Click the top-right corner to change tool|右上隅をクリックしてツールを切り替え|Oben rechts klicken, um das Werkzeug zu wechseln|Cliquer en haut à droite pour changer d’outil
滚轮切图|Wheel to switch images|ホイールで画像を切り替え|Mit dem Mausrad Bilder wechseln|Molette pour changer d’image
Ctrl+滚轮缩放|Ctrl+wheel to zoom|Ctrl＋ホイールでズーム|Strg+Mausrad zum Zoomen|Ctrl+molette pour zoomer
Esc 返回|Esc to return|Esc で戻る|Esc zum Zurückkehren|Échap pour revenir
选区位置|Selection position|選択範囲の位置|Auswahlposition|Position de la sélection
竖屏|Portrait|縦|Hochformat|Portrait
横屏|Landscape|横|Querformat|Paysage
软件|Software|ソフトウェア|Software|Logiciel
新文件名|New filename|新しいファイル名|Neuer Dateiname|Nouveau nom de fichier
更多|More|その他|Mehr|Plus
切换到下一页|Next page|次のページ|Nächste Seite|Page suivante
桌面全局|Global shortcuts|グローバル|Systemweit|Raccourcis globaux
图片编辑|Image editing|画像編集|Bildbearbeitung|Modification d’image
绘图窗口|Drawing window|描画ウィンドウ|Zeichenfenster|Fenêtre de dessin
查找功能或快捷键|Search commands or shortcuts|機能やキーを検索|Funktionen oder Kürzel suchen|Rechercher une commande ou un raccourci
功能|Command|機能|Funktion|Commande
快捷键|Shortcut|ショートカット|Tastenkürzel|Raccourci
正在查找摄像头|Searching for cameras|カメラを検索中|Kameras werden gesucht|Recherche de caméras
放弃录像|Discard recording|録画を破棄|Aufnahme verwerfen|Abandonner l’enregistrement
取消连接|Cancel connection|接続をキャンセル|Verbindung abbrechen|Annuler la connexion
成片中摄像头大小|Camera overlay size|カメラ映像のサイズ|Größe des Kamerabilds|Taille de l’incrustation
GIF 画质|GIF quality|GIF 画質|GIF-Qualität|Qualité GIF
{name} · 第 {page} 页|{name} · Page {page}|{name} · {page} ページ|{name} · Seite {page}|{name} · Page {page}
保存更改|Save changes|変更を保存|Änderungen speichern|Enregistrer les modifications
未命名|Untitled|無題|Unbenannt|Sans titre
API 密钥|API key|API キー|API-Schlüssel|Clé API
识别 / 翻译模型|OCR / translation model|認識・翻訳モデル|OCR- / Übersetzungsmodell|Modèle OCR / traduction
翻译目标语言|Translate into|翻訳先の言語|Zielsprache|Langue cible
在此 Windows 用户下记住密钥|Remember key for this Windows user|この Windows ユーザーのキーを記憶|Schlüssel für diesen Windows-Benutzer merken|Mémoriser la clé pour cet utilisateur Windows
请填写密钥、识别 / 翻译模型名称和翻译目标语言。|Enter an API key, model name and target language.|API キー、モデル名、翻訳先の言語を入力してください。|API-Schlüssel, Modellnamen und Zielsprache eingeben.|Saisissez la clé API, le nom du modèle et la langue cible.
Windows 无法保存密钥，取消勾选后可在本次会话使用。|Windows could not save the key. Clear the checkbox to use it for this session.|キーを保存できません。チェックを外すと今回のみ使用できます。|Windows konnte den Schlüssel nicht speichern. Ohne Häkchen gilt er für diese Sitzung.|Windows ne peut pas enregistrer la clé. Décochez la case pour l’utiliser pendant cette session.
截图识字|Capture text|画面の文字認識|Text aus Aufnahme lesen|Reconnaissance de texte
原文|Original text|原文|Originaltext|Texte original
译文|Translation|訳文|Übersetzung|Traduction
复制原文|Copy original|原文をコピー|Original kopieren|Copier l’original
复制译文|Copy translation|訳文をコピー|Übersetzung kopieren|Copier la traduction
识别完成|Recognition complete|認識完了|Erkennung abgeschlossen|Reconnaissance terminée
翻译完成|Translation complete|翻訳完了|Übersetzung abgeschlossen|Traduction terminée
保存并翻译|Save and translate|保存して翻訳|Speichern und übersetzen|Enregistrer et traduire
保存并识别|Save and recognize|保存して認識|Speichern und erkennen|Enregistrer et reconnaître
正在翻译为{language}|Translating into {language}|{language} に翻訳中|Übersetze nach {language}|Traduction en {language}
正在识别原文|Recognizing text|原文を認識中|Text wird erkannt|Reconnaissance en cours
未识别到文字|No text recognized|文字が見つかりません|Kein Text erkannt|Aucun texte reconnu
首次使用请配置 Gemini。|Configure Gemini before first use.|初めに Gemini を設定してください。|Gemini vor der ersten Nutzung einrichten.|Configurez Gemini avant la première utilisation.
页码|Pages|ページ|Seiten|Pages
第 {n} 页|Page {n}|{n} ページ|Seite {n}|Page {n}
文字来源|Text source|テキストの取得元|Textquelle|Source du texte
分辨率（DPI）|Resolution (DPI)|解像度（DPI）|Auflösung (DPI)|Résolution (DPI)
本地提取 · 扫描页保留图片|Extract locally and keep scanned pages as images|ローカルで抽出し、スキャンページは画像として保持|Lokal extrahieren, gescannte Seiten als Bilder behalten|Extraire localement et conserver les scans en images
含图片或无文字的页使用 Gemini OCR|Use Gemini OCR for pages with images or no text|画像を含むページや文字のないページに Gemini OCR を使用|Gemini-OCR für Seiten mit Bildern oder ohne Text|Utiliser Gemini OCR pour les pages avec images ou sans texte
全部选定页使用 Gemini OCR|Use Gemini OCR for all selected pages|選択した全ページに Gemini OCR を使用|Gemini-OCR für alle ausgewählten Seiten|Utiliser Gemini OCR pour toutes les pages sélectionnées
选择输出目录（会新建分页文件夹）|Choose output folder (a page subfolder will be created)|出力先を選択（ページ用フォルダーを作成）|Ausgabeordner wählen (Seiten-Unterordner wird erstellt)|Choisir le dossier de sortie (un sous-dossier sera créé)
可选当前页、全部页，也可直接输入页码范围。|Select the current page, all pages, or enter a page range.|現在のページ、全ページ、または範囲を指定してください。|Aktuelle Seite, alle Seiten oder Seitenbereich wählen.|Sélectionnez la page actuelle, toutes les pages ou une plage.
每行可编辑。用 Tab 分隔单元格，相邻的表格行将合成 Word 表格。|Edit each line. Separate cells with Tab. Adjacent table rows form a Word table.|各行を編集できます。セルを Tab で区切ると、隣接する表の行が Word の表になります。|Zeilen bearbeiten, Zellen mit Tab trennen. Benachbarte Tabellenzeilen ergeben eine Word-Tabelle.|Modifiez chaque ligne. Séparez les cellules par Tab. Les lignes contiguës formeront un tableau Word.
PNG 导出失败|PNG export failed|PNG の書き出しに失敗|PNG-Export fehlgeschlagen|Échec de l’exportation PNG
Word 导出失败|Word export failed|Word の書き出しに失敗|Word-Export fehlgeschlagen|Échec de l’exportation Word
新文档|New document|新規文書|Neues Dokument|Nouveau document
前移|Move forward|前へ|Nach vorne|Avancer
后移|Move backward|後ろへ|Nach hinten|Reculer
替换|Replace|置き換え|Ersetzen|Remplacer
空白页|Blank page|空白ページ|Leere Seite|Page vierge
删除页|Delete page|ページを削除|Seite löschen|Supprimer la page
旋转页|Rotate page|ページを回転|Seite drehen|Pivoter la page
删除对象|Delete object|オブジェクトを削除|Objekt löschen|Supprimer l’objet
编辑文字|Edit text|文字を編集|Text bearbeiten|Modifier le texte
插入文件|Insert file|ファイルを挿入|Datei einfügen|Insérer un fichier
插入文字|Insert text|文字を挿入|Text einfügen|Insérer du texte
字号（pt）|Font size (pt)|文字サイズ（pt）|Schriftgröße (pt)|Corps (pt)
适应窗口大小|Fit to window|ウィンドウに合わせる|An Fenster anpassen|Adapter à la fenêtre
点击页面选择插入位置|Click the page to choose the insertion point|挿入位置をクリックしてください|Einfügeposition auf der Seite anklicken|Cliquez sur la page à l’emplacement voulu
双击文字或图片可替换，滚轮翻页|Double-click text or an image to replace it. Scroll to turn pages.|文字や画像をダブルクリックして置き換え。ホイールでページ移動。|Text oder Bild per Doppelklick ersetzen. Mausrad zum Blättern.|Double-cliquez sur un texte ou une image pour le remplacer. Défilez pour changer de page.
拖动可移动对象，拖右下角可调整尺寸|Drag to move the object. Drag its lower-right corner to resize.|ドラッグで移動、右下隅をドラッグしてサイズ変更。|Objekt ziehen oder an der rechten unteren Ecke skalieren.|Glissez l’objet pour le déplacer ou son coin inférieur droit pour le redimensionner.
打印机|Printer|プリンター|Drucker|Imprimante
纸张|Paper|用紙|Papier|Papier
方向|Orientation|向き|Ausrichtung|Orientation
色彩|Color|カラー|Farbe|Couleur
双面|Duplex|両面|Beidseitig|Recto verso
份数|Copies|部数|Exemplare|Exemplaires
起始页|First page|開始ページ|Erste Seite|Première page
结束页|Last page|終了ページ|Letzte Seite|Dernière page
彩色|Color|カラー|Farbe|Couleur
单面|Single-sided|片面|Einseitig|Recto
自动|Automatic|自動|Automatisch|Automatique
短边翻转|Flip on short edge|短辺とじ|An kurzer Kante wenden|Retourner sur le petit côté
长边翻转|Flip on long edge|長辺とじ|An langer Kante wenden|Retourner sur le grand côté
保存为 PDF|Save as PDF|PDF として保存|Als PDF speichern|Enregistrer en PDF
像素|Pixels|ピクセル|Pixel|Pixels
比例|Ratio|比率|Verhältnis|Proportions
宽|Width|幅|Breite|Largeur
高|Height|高さ|Höhe|Hauteur
录制来源|Recording source|録画ソース|Aufnahmequelle|Source vidéo
窗口或对象|Window or object|ウィンドウまたはオブジェクト|Fenster oder Objekt|Fenêtre ou objet
整个屏幕|Entire screen|画面全体|Gesamter Bildschirm|Écran entier
整个屏幕（不含任务栏）|Screen excluding taskbar|タスクバーを除く全画面|Bildschirm ohne Taskleiste|Écran sans la barre des tâches
重复上次区域|Repeat last region|前回の領域を使用|Letzten Bereich wiederholen|Réutiliser la dernière zone
摄像头|Camera|カメラ|Kamera|Caméra
音频|Audio|音声|Audio|Audio
录制选项|Recording options|録画オプション|Aufnahmeoptionen|Options d’enregistrement
音频和摄像头|Audio and camera|音声とカメラ|Audio und Kamera|Audio et caméra
录制中|Recording|録画中|Aufnahme läuft|Enregistrement en cours
已暂停|Paused|一時停止中|Pausiert|En pause
正在保存|Saving|保存中|Wird gespeichert|Enregistrement en cours
高清|High quality|高画質|Hohe Qualität|Haute qualité
均衡|Balanced|標準|Ausgewogen|Équilibré
小体积|Small file|小容量|Kleine Datei|Petit fichier
入点|In point|開始点|Einstiegspunkt|Point d’entrée
出点|Out point|終了点|Ausstiegspunkt|Point de sortie
入|In|開始|Ein|Entrée
出|Out|終了|Aus|Sortie
剪辑时间轴|Clip timeline|クリップのタイムライン|Clip-Zeitleiste|Chronologie de l’extrait
单击播放或暂停|Click to play or pause|クリックで再生／一時停止|Zum Abspielen oder Pausieren klicken|Cliquer pour lire ou mettre en pause
正在导出片段|Exporting clip|クリップを書き出し中|Clip wird exportiert|Exportation de l’extrait
发送|Send|送信|Senden|Envoyer
保存并发送|Save and send|保存して送信|Speichern und senden|Enregistrer et envoyer
图片修改提示词|Image editing prompt|画像編集の指示|Bildbearbeitungsanweisung|Consigne de retouche
希望怎样修改当前图片？|How should this image be edited?|この画像をどのように編集しますか？|Wie soll das Bild bearbeitet werden?|Comment souhaitez-vous modifier cette image ?
请输入图片修改提示词。|Enter an image editing prompt.|画像編集の指示を入力してください。|Anweisung zur Bildbearbeitung eingeben.|Saisissez une consigne de retouche.
Gemini 正在修改图片|Gemini is editing the image|Gemini が画像を編集中|Gemini bearbeitet das Bild|Gemini modifie l’image
服务器|Server|サーバー|Server|Serveur
端口|Port|ポート|Port|Port
密码|Password|パスワード|Passwort|Mot de passe
用户名|Username|ユーザー名|Benutzername|Nom d’utilisateur
连接方式|Protocol|接続方式|Protokoll|Protocole
远程 PNG 路径|Remote PNG path|リモート PNG パス|PNG-Zielpfad|Chemin PNG distant
FTPS（显式 TLS）|FTPS (explicit TLS)|FTPS（明示的 TLS）|FTPS (explizites TLS)|FTPS (TLS explicite)
FTP（明文）|FTP (unencrypted)|FTP（暗号化なし）|FTP (unverschlüsselt)|FTP (non chiffré)
正在上传|Uploading|アップロード中|Wird hochgeladen|Téléversement en cours
上传完成|Upload complete|アップロード完了|Upload abgeschlossen|Téléversement terminé
上传 PNG|Upload PNG|PNG をアップロード|PNG hochladen|Téléverser le PNG
上传会写入指定的远程路径。|The upload writes to the specified remote path.|指定したリモートパスに書き込みます。|Der Upload schreibt an den angegebenen Zielpfad.|Le fichier sera écrit au chemin distant indiqué.
请填写服务器、端口和远程文件路径|Enter the server, port and remote path|サーバー、ポート、リモートパスを入力してください|Server, Port und Zielpfad eingeben|Saisissez le serveur, le port et le chemin distant
软件更新|Software update|ソフトウェア更新|Softwareupdate|Mise à jour
新版 {version} 已下载，安装后可继续使用。|Version {version} is ready to install. Install it to continue.|バージョン {version} をダウンロードしました。インストールして続行してください。|Version {version} wurde heruntergeladen. Zum Fortfahren installieren.|La version {version} a été téléchargée. Installez-la pour continuer.
立即更新|Update now|今すぐ更新|Jetzt aktualisieren|Mettre à jour
退出|Exit|終了|Beenden|Quitter
更新失败|Update failed|更新失敗|Update fehlgeschlagen|Échec de la mise à jour
格式转换|Format conversion|形式変換|Formatkonvertierung|Conversion de format
仅支持动态 WebP 转换|Only animated WebP conversion is supported|アニメーション WebP のみ変換できます|Nur animierte WebP-Dateien werden konvertiert|Seuls les WebP animés sont convertis
静态 WebP 无需转换为 GIF|Static WebP images do not need GIF conversion|静止 WebP は GIF に変換する必要がありません|Statische WebP-Bilder müssen nicht in GIF umgewandelt werden|Les images WebP fixes ne nécessitent pas de conversion en GIF
选择 WebP 图片|Select WebP image|WebP 画像を選択|WebP-Bild auswählen|Choisir une image WebP
导出 GIF|Export GIF|GIF を書き出す|GIF exportieren|Exporter en GIF
正在转换图片…|Converting image…|画像を変換中…|Bild wird konvertiert…|Conversion de l’image…
请选择有效的 WebP 图片|Select a valid WebP image|有効な WebP 画像を選択してください|Bitte ein gültiges WebP-Bild auswählen|Choisissez une image WebP valide
图片转换失败|Image conversion failed|画像の変換に失敗しました|Bildkonvertierung fehlgeschlagen|Échec de la conversion de l’image
覆盖现有文件？|Overwrite the existing file?|既存のファイルを上書きしますか？|Vorhandene Datei überschreiben?|Remplacer le fichier existant ?
自定义|Custom|カスタム|Eigene Größe|Personnalisé
图标边长|Icon side length|アイコンの一辺|Kantenlänge|Côté de l’icône
选择 PNG 图片|Select PNG image|PNG 画像を選択|PNG-Bild auswählen|Choisir une image PNG
导出 ICO|Export ICO|ICO を書き出す|ICO exportieren|Exporter en ICO
请使用 .ico 扩展名。|Use the .ico file extension.|拡張子は .ico を指定してください。|Bitte die Dateiendung .ico verwenden.|Utilisez l’extension .ico."""

