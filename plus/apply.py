#!/usr/bin/env python3
# Titanium+ : applies the Titanium+ changes on top of a Chromium tree that
# already has the Vanadium patches and Titanium's patch.sh applied.
#
# Usage: python3 plus/apply.py <chromium/src>
#
# Every edit is anchored on exact text. If an anchor is missing (because
# Chromium/Titanium changed), the script stops with a clear message so the
# edit can be updated for the new version instead of silently being skipped.

import shutil
import sys
from pathlib import Path

SRC = Path(sys.argv[1]).resolve()
PLUS = Path(__file__).resolve().parent
FAILED = []


def edit(path, old, new, count=1):
    """Replaces `old` with `new` exactly `count` times (0 = all, at least 1)."""
    p = SRC / path
    text = p.read_text()
    if new in text and old not in text:
        print(f"  = {path}: already applied")
        return
    n = text.count(old)
    if n == 0 or (count and n < count):
        FAILED.append(f"{path}: anchor not found: {old.strip()[:90]!r}")
        return
    p.write_text(text.replace(old, new, n if count == 0 else count))
    print(f"  + {path}")


def edit_first(path, options):
    """Applies the first (old, new) pair whose anchor exists."""
    p = SRC / path
    text = p.read_text()
    if any(new in text for _, new in options):
        print(f"  = {path}: already applied")
        return
    for old, new in options:
        if old in text:
            p.write_text(text.replace(old, new, 1))
            print(f"  + {path}")
            return
    FAILED.append(f"{path}: none of {len(options)} anchors found")


print("Titanium+: applying changes to", SRC)

# ---------------------------------------------------------------------------
# 1. Installing PWAs without Google Play.
#
# Chromium asks Google Play to build ("mint") a WebAPK. Only Chrome may do
# that, so in every other Chromium browser "Install app" fails. Instead,
# install the site as a standalone web app shortcut that opens in its own
# window (WebappActivity), which needs no Play Store.
# ---------------------------------------------------------------------------
edit(
    "chrome/browser/webapps/webapps_client_android.cc",
    """void WebappsClientAndroid::InstallWebApk(content::WebContents* web_contents,
                                         const AddToHomescreenParams& params) {
""",
    """void WebappsClientAndroid::InstallWebApk(content::WebContents* web_contents,
                                         const AddToHomescreenParams& params) {
  // Titanium+: no WebAPK minting server is available for this browser, so
  // install the web app as a standalone app that opens in its own window.
  if ((true)) {
    ShortcutInfo titanium_info = *(params.shortcut_info);
    if (titanium_info.display != blink::mojom::DisplayMode::kFullscreen &&
        titanium_info.display != blink::mojom::DisplayMode::kMinimalUi) {
      titanium_info.display = blink::mojom::DisplayMode::kStandalone;
    }
    ShortcutHelper::AddToLauncherWithSkBitmap(web_contents, titanium_info,
                                              params.primary_icon,
                                              params.installable_status);
    return;
  }
""",
)

# ---------------------------------------------------------------------------
# 2. Installed apps open with a slim app bar (title + extensions + menu),
#    like desktop PWAs in Brave/Chrome. Can be turned off in the Titanium+
#    options for a full-screen window.
# ---------------------------------------------------------------------------
edit(
    "chrome/android/java/src/org/chromium/chrome/browser/webapps/WebappIntentDataProvider.java",
    """    private @DisplayMode.EnumType int resolveDisplayMode() {
""",
    """    private @DisplayMode.EnumType int resolveDisplayMode() {
        // Titanium+: show the app bar (with the extensions button) in installed apps.
        if (!isWebApkActivity()
                && mWebappExtras.displayMode == DisplayMode.STANDALONE
                && org.chromium.base.ContextUtils.getAppSharedPreferences()
                        .getBoolean("titanium_plus_pwa_bar", true)) {
            return DisplayMode.MINIMAL_UI;
        }
""",
)

# On "desktop" Android devices (ChromeOS/ARC reports FEATURE_PC) Chromium hides
# the minimal-ui bar and expects the Android 15 desktop app header, which only
# exists for Play-minted WebAPKs/TWAs. Keep the bar for our own web apps.
edit(
    "chrome/android/java/src/org/chromium/chrome/browser/browserservices/trustedwebactivityui/controller/TrustedWebActivityBrowserControlsVisibilityManager.java",
    """                && !mIsInDesktopWindow
                && !DeviceInfo.isDesktop()
""",
    """                && ((!mIsInDesktopWindow && !DeviceInfo.isDesktop())
                        || !mIntentDataProvider.isWebApkActivity())
""",
)

# ---------------------------------------------------------------------------
# 3. Extensions button + pinned extensions inside the app bar.
#
# ToolbarManager already creates the extensions toolbar for any toolbar layout
# that contains `extensions_toolbar_container_stub` (Titanium removed the
# tablet-only cast). Add that stub to the custom-tab/web-app toolbar and make
# room for it next to the menu button.
# ---------------------------------------------------------------------------
edit(
    "chrome/android/java/res/layout/new_custom_tab_toolbar.xml",
    """    <FrameLayout
        android:id="@+id/action_buttons"
        android:layout_width="match_parent"
        android:layout_height="match_parent" />
""",
    """    <FrameLayout
        android:id="@+id/action_buttons"
        android:layout_width="match_parent"
        android:layout_height="match_parent" />

    <!-- Titanium+: extensions toolbar (pinned extensions + puzzle menu). -->
    <ViewStub
        android:id="@+id/extensions_toolbar_container_stub"
        android:inflatedId="@+id/extensions_toolbar_container"
        android:layout_width="wrap_content"
        android:layout_height="?attr/toolbarButtonHeight"
        android:layout_gravity="end|center_vertical" />
""",
)

TOOLBAR = "chrome/android/java/src/org/chromium/chrome/browser/customtabs/features/toolbar/CustomTabToolbar.java"
edit(
    TOOLBAR,
    """    @Override
    protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
        int measuredWidth = MeasureSpec.getSize(widthMeasureSpec);
""",
    """    // Titanium+: extensions toolbar inside the custom tab / web app toolbar.
    private org.chromium.chrome.browser.toolbar.extensions.@Nullable ExtensionsToolbarCoordinator
            mTitaniumExtCoordinator;
    private int mTitaniumExtEndOffset = -1;
    private int mTitaniumExtAvailableWidth;
    private int mTitaniumExtLastWidth = -1;
    private boolean mTitaniumExtDirty;

    @Override
    public void setExtensionsToolbarCoordinator(
            org.chromium.chrome.browser.toolbar.extensions.@Nullable ExtensionsToolbarCoordinator
                    extensionsToolbarCoordinator) {
        mTitaniumExtCoordinator = extensionsToolbarCoordinator;
        requestLayout();
    }

    /** Titanium+: called by the buttons view binder with the room left for extensions. */
    void setTitaniumExtensionsSlot(int endOffset, int availableWidth) {
        mTitaniumExtEndOffset = endOffset;
        mTitaniumExtAvailableWidth = Math.max(0, availableWidth);
    }

    private void titaniumMeasureExtensions(int heightMeasureSpec) {
        View ext = findViewById(R.id.extensions_toolbar_container);
        View locationBar = findViewById(R.id.location_bar_frame_layout);
        if (ext == null || locationBar == null || mTitaniumExtEndOffset < 0) return;
        int used = 0;
        if (ext.getVisibility() != View.GONE && mTitaniumExtAvailableWidth > 0) {
            int height = MeasureSpec.getSize(heightMeasureSpec);
            ext.measure(
                    MeasureSpec.makeMeasureSpec(mTitaniumExtAvailableWidth, MeasureSpec.AT_MOST),
                    height > 0
                            ? MeasureSpec.makeMeasureSpec(height, MeasureSpec.AT_MOST)
                            : MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED));
            used = Math.min(ext.getMeasuredWidth(), mTitaniumExtAvailableWidth);
        }
        FrameLayout.LayoutParams extLp = (FrameLayout.LayoutParams) ext.getLayoutParams();
        extLp.gravity = Gravity.END | Gravity.CENTER_VERTICAL;
        extLp.setMarginStart(0);
        extLp.setMarginEnd(mTitaniumExtEndOffset);
        extLp.width = used > 0 ? used : FrameLayout.LayoutParams.WRAP_CONTENT;
        MarginLayoutParams locationLp = (MarginLayoutParams) locationBar.getLayoutParams();
        locationLp.setMarginEnd(mTitaniumExtEndOffset + used);
        if (used != mTitaniumExtLastWidth) {
            mTitaniumExtLastWidth = used;
            mTitaniumExtDirty = true;
        }
    }

    @Override
    protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
        titaniumMeasureExtensions(heightMeasureSpec);
        int measuredWidth = MeasureSpec.getSize(widthMeasureSpec);
""",
)
# Make sure the toolbar snapshot used while scrolling is refreshed when the
# extension icons change size.
edit(
    TOOLBAR,
    """    public CaptureReadinessResult isReadyForTextureCapture() {
        CustomTabCaptureStateToken currentToken = generateCaptureStateToken();
""",
    """    public CaptureReadinessResult isReadyForTextureCapture() {
        if (mTitaniumExtDirty) {
            mTitaniumExtDirty = false;
            return CaptureReadinessResult.readyWithSnapshotDifference(
                    ToolbarSnapshotDifference.OPTIONAL_BUTTON);
        }
        CustomTabCaptureStateToken currentToken = generateCaptureStateToken();
""",
)
edit(
    "chrome/android/java/src/org/chromium/chrome/browser/customtabs/features/toolbar/CustomTabToolbarButtonsViewBinder.java",
    """        positionLocationBar(view, model, posParams);
""",
    """        // Titanium+: the extensions toolbar takes what is left before the location bar.
        view.setTitaniumExtensionsSlot(
                posParams.totalEndAlignedButtonWidth, posParams.availableWidth);
        positionLocationBar(view, model, posParams);
""",
)

# ---------------------------------------------------------------------------
# 4. Configurable extension pop-up layout.
#
# Modes (SharedPreferences "titanium_plus_popup_mode"):
#   0 automatic (Titanium default: full screen on phones, natural size on
#     large screens), 1 natural size next to the button, 2 full screen,
#   3 bottom panel, 4 centered window.
# "titanium_plus_popup_height_pct" sets the panel/window height (30-100).
# ---------------------------------------------------------------------------
CONTENTS_JAVA = "chrome/browser/ui/android/extensions/java/src/org/chromium/chrome/browser/ui/extensions/ExtensionActionPopupContents.java"
edit(
    CONTENTS_JAVA,
    """    @CalledByNative
    private void onLoaded() {
""",
    """    /** Titanium+: whether the popup should be sized by the browser instead of its content. */
    @CalledByNative
    private static boolean titaniumUseFixedSize() {
        int mode =
                org.chromium.base.ContextUtils.getAppSharedPreferences()
                        .getInt("titanium_plus_popup_mode", 0);
        if (mode == 1) return false;
        if (mode >= 2) return true;
        return org.chromium.base.ContextUtils.getApplicationContext()
                        .getResources()
                        .getConfiguration()
                        .smallestScreenWidthDp
                < 600;
    }

    @CalledByNative
    private void onLoaded() {
""",
)

CONTENTS_CC = "chrome/browser/ui/android/extensions/extension_action_popup_contents.cc"
FIXED = "Java_ExtensionActionPopupContents_titaniumUseFixedSize(AttachCurrentThread())"
# Titanium decides "phone => full screen". Make that decision follow the setting.
edit_first(
    CONTENTS_CC,
    [
        (
            "if (ui::GetDeviceFormFactor() == ui::DEVICE_FORM_FACTOR_PHONE) return;",
            f"if ({FIXED}) return;",
        ),
        (
            "  render_frame_host->GetView()->EnableAutoResize(kMinSize, kMaxSize);",
            f"  if ({FIXED}) return;\n  render_frame_host->GetView()->EnableAutoResize(kMinSize, kMaxSize);",
        ),
    ],
)
edit_first(
    CONTENTS_CC,
    [
        (
            "if (ui::GetDeviceFormFactor() == ui::DEVICE_FORM_FACTOR_PHONE) Java_ExtensionActionPopupContents_resizeDueToAutoResize(",
            f"if ({FIXED}) Java_ExtensionActionPopupContents_resizeDueToAutoResize(",
        ),
        (
            """  Java_ExtensionActionPopupContents_onLoaded(AttachCurrentThread(),
                                             java_object_);
""",
            f"""  Java_ExtensionActionPopupContents_onLoaded(AttachCurrentThread(),
                                             java_object_);
  if ({FIXED}) {{
    Java_ExtensionActionPopupContents_resizeDueToAutoResize(
        AttachCurrentThread(), java_object_, 100000, 100000);
  }}
""",
        ),
    ],
)

POPUP = "chrome/browser/ui/android/toolbar/java/src/org/chromium/chrome/browser/toolbar/extensions/ExtensionActionPopup.java"
edit(
    POPUP,
    """                                new ViewRectProvider(anchorView))
""",
    """                                titaniumCreateRectProvider(anchorView))
""",
)
edit(
    POPUP,
    """    /** Cleans up resources used by this popup. */
""",
    """    // Titanium+: configurable popup layout.
    private org.chromium.ui.widget.@Nullable RectProvider mTitaniumRectProvider;

    private static int titaniumPopupMode() {
        return org.chromium.base.ContextUtils.getAppSharedPreferences()
                .getInt("titanium_plus_popup_mode", 0);
    }

    private org.chromium.ui.widget.RectProvider titaniumCreateRectProvider(View anchorView) {
        if (titaniumPopupMode() < 2) return new ViewRectProvider(anchorView);
        mTitaniumRectProvider = new org.chromium.ui.widget.RectProvider(new android.graphics.Rect());
        return mTitaniumRectProvider;
    }

    /** Sizes and places the popup for the full screen / bottom panel / centered modes. */
    private boolean titaniumApplyFixedLayout() {
        int mode = titaniumPopupMode();
        if (mode < 2 || mTitaniumRectProvider == null) return false;
        View decor = mActivity.getWindow().getDecorView();
        android.graphics.Rect frame = new android.graphics.Rect();
        decor.getWindowVisibleDisplayFrame(frame);
        if (frame.isEmpty()) {
            int[] location = new int[2];
            decor.getLocationOnScreen(location);
            frame.set(
                    location[0],
                    location[1],
                    location[0] + decor.getWidth(),
                    location[1] + decor.getHeight());
        }
        if (frame.isEmpty()) return false;
        int pct =
                org.chromium.base.ContextUtils.getAppSharedPreferences()
                        .getInt("titanium_plus_popup_height_pct", 60);
        pct = Math.max(30, Math.min(100, pct));
        int width;
        int height;
        android.graphics.Rect anchor;
        int vertical;
        if (mode == 2) {
            width = frame.width();
            height = frame.height();
            anchor = new android.graphics.Rect(frame.left, frame.top - 1, frame.right, frame.top);
            vertical = AnchoredPopupWindow.VerticalOrientation.BELOW;
        } else if (mode == 3) {
            width = frame.width();
            height = frame.height() * pct / 100;
            anchor =
                    new android.graphics.Rect(
                            frame.left, frame.bottom, frame.right, frame.bottom + 1);
            vertical = AnchoredPopupWindow.VerticalOrientation.ABOVE;
        } else {
            width = frame.width() * 92 / 100;
            height = frame.height() * pct / 100;
            int top = frame.top + (frame.height() - height) / 2;
            anchor = new android.graphics.Rect(frame.left, top - 1, frame.right, top);
            vertical = AnchoredPopupWindow.VerticalOrientation.BELOW;
        }
        mPopupWindow.setMargin(0);
        mPopupWindow.setPreferredVerticalOrientation(vertical);
        mPopupWindow.setPreferredHorizontalOrientation(
                AnchoredPopupWindow.HorizontalOrientation.CENTER);
        mTitaniumRectProvider.setRect(anchor);
        mPopupWindow.setDesiredContentSize(width, height);
        mContents.getWebContents().setSize(width, height);
        return true;
    }

    /** Cleans up resources used by this popup. */
""",
)
edit(
    POPUP,
    """        public void resizeDueToAutoResize(int width, int height) {
""",
    """        public void resizeDueToAutoResize(int width, int height) {
            if (titaniumApplyFixedLayout()) return;
""",
)
edit(
    POPUP,
    """        public void onLoaded() {
            mPopupWindow.show();
""",
    """        public void onLoaded() {
            titaniumApplyFixedLayout();
            mPopupWindow.show();
""",
)

# ---------------------------------------------------------------------------
# 5. "Titanium+" options (menu item + dialog).
# ---------------------------------------------------------------------------
JAVA_DIR = "chrome/android/java/src/org/chromium/chrome/browser/titaniumplus"
(SRC / JAVA_DIR).mkdir(parents=True, exist_ok=True)
shutil.copy(PLUS / "java" / "TitaniumPlusSettings.java", SRC / JAVA_DIR / "TitaniumPlusSettings.java")
print(f"  + {JAVA_DIR}/TitaniumPlusSettings.java")
edit(
    "chrome/android/chrome_java_sources.gni",
    """chrome_java_sources = [
""",
    """chrome_java_sources = [
  "java/src/org/chromium/chrome/browser/titaniumplus/TitaniumPlusSettings.java",
""",
)
edit(
    "chrome/android/java/res/values/ids.xml",
    """<item type="id" name="manage_all_windows_menu_id" />""",
    """<item type="id" name="manage_all_windows_menu_id" /><item type="id" name="titanium_plus_settings_menu_id" />""",
)
edit(
    "chrome/android/java/src/org/chromium/chrome/browser/app/ChromeActivity.java",
    """        if (id == R.id.preferences_id) {
            if (shouldOpenSettingsInTab()) {""",
    """        if (id == R.id.titanium_plus_settings_menu_id) {
            org.chromium.chrome.browser.titaniumplus.TitaniumPlusSettings.show(this);
            return true;
        }

        if (id == R.id.preferences_id) {
            if (shouldOpenSettingsInTab()) {""",
)
edit(
    "chrome/android/java/src/org/chromium/chrome/browser/tabbed_mode/TabbedAppMenuPropertiesDelegate.java",
    """        // Settings
        modelList.add(buildSettingsItem());
""",
    """        // Settings
        modelList.add(buildSettingsItem());

        // Titanium+ options
        {
            PropertyModel titaniumModel =
                    AppMenuItemUtils.buildModelForStandardMenuItem(
                            mContext,
                            getAppMenuItemTheme(),
                            R.id.titanium_plus_settings_menu_id,
                            R.string.menu_settings,
                            shouldShowIconBeforeItem() ? R.drawable.settings_cog : Resources.ID_NULL,
                            isMenuIconAtStart());
            titaniumModel.set(
                    AppMenuItemProperties.TITLE,
                    org.chromium.chrome.browser.titaniumplus.TitaniumPlusSettings.MENU_TITLE);
            modelList.add(new ListItem(AppMenuHandler.AppMenuItemType.STANDARD, titaniumModel));
        }
""",
)
edit(
    "chrome/android/java/src/org/chromium/chrome/browser/customtabs/CustomTabAppMenuPropertiesDelegate.java",
    """                modelList.add(buildPageZoomItem(currentTab));
            }
        }
        return modelList;
    }
""",
    """                modelList.add(buildPageZoomItem(currentTab));
            }
        }

        // Titanium+ options (also reachable from installed apps).
        modelList.add(
                new MVCListAdapter.ListItem(
                        AppMenuHandler.AppMenuItemType.STANDARD,
                        AppMenuItemUtils.buildBaseModelForTextItem(
                                        getAppMenuItemTheme(),
                                        R.id.titanium_plus_settings_menu_id,
                                        isMenuIconAtStart())
                                .with(
                                        AppMenuItemProperties.TITLE,
                                        org.chromium.chrome.browser.titaniumplus
                                                .TitaniumPlusSettings.MENU_TITLE)
                                .build()));
        return modelList;
    }
""",
)

if FAILED:
    print("\nTitanium+: some edits could not be applied (Chromium/Titanium changed):")
    for f in FAILED:
        print("  !", f)
    sys.exit(1)
print("Titanium+: all changes applied.")
