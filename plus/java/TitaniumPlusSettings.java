// Titanium+ options dialog.
// Licensed under the same terms as Chromium (BSD-style).

package org.chromium.chrome.browser.titaniumplus;

import android.app.Activity;
import android.content.SharedPreferences;
import android.util.TypedValue;
import android.view.View;
import android.widget.CheckBox;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;

import androidx.appcompat.app.AlertDialog;

import org.chromium.base.ContextUtils;
import org.chromium.build.annotations.NullMarked;

/**
 * Small settings dialog for the Titanium+ additions: how extension pop-ups open and whether
 * installed web apps show the app bar with the extensions button.
 *
 * <p>Values are stored in the app SharedPreferences so that code in other modules (toolbar,
 * extensions, webapps) can read them without depending on this class.
 */
@NullMarked
public final class TitaniumPlusSettings {
    public static final String MENU_TITLE = "Titanium+ (extensões e apps)";

    public static final String PREF_POPUP_MODE = "titanium_plus_popup_mode";
    public static final String PREF_POPUP_HEIGHT_PCT = "titanium_plus_popup_height_pct";
    public static final String PREF_PWA_BAR = "titanium_plus_pwa_bar";

    private static final String[] POPUP_MODES = {
        "Automático (tela cheia no celular, tamanho normal em telas grandes)",
        "Tamanho normal, ao lado do botão",
        "Tela cheia",
        "Painel na parte de baixo",
        "Janela no centro",
    };

    private TitaniumPlusSettings() {}

    public static void show(Activity activity) {
        SharedPreferences prefs = ContextUtils.getAppSharedPreferences();
        int pad = dp(activity, 20);

        LinearLayout root = new LinearLayout(activity);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(pad, dp(activity, 8), pad, 0);

        root.addView(header(activity, "Como o pop-up das extensões abre"));
        RadioGroup modes = new RadioGroup(activity);
        int current = prefs.getInt(PREF_POPUP_MODE, 0);
        for (int i = 0; i < POPUP_MODES.length; i++) {
            RadioButton button = new RadioButton(activity);
            button.setId(View.generateViewId());
            button.setText(POPUP_MODES[i]);
            button.setTag(i);
            modes.addView(button);
            if (i == current) button.setChecked(true);
        }
        root.addView(modes);

        TextView heightLabel = new TextView(activity);
        heightLabel.setPadding(0, dp(activity, 12), 0, 0);
        SeekBar height = new SeekBar(activity);
        height.setMax(70); // 30% .. 100%
        int pct = Math.max(30, Math.min(100, prefs.getInt(PREF_POPUP_HEIGHT_PCT, 60)));
        height.setProgress(pct - 30);
        heightLabel.setText(heightText(pct));
        height.setOnSeekBarChangeListener(
                new SeekBar.OnSeekBarChangeListener() {
                    @Override
                    public void onProgressChanged(SeekBar bar, int progress, boolean fromUser) {
                        heightLabel.setText(heightText(progress + 30));
                        prefs.edit().putInt(PREF_POPUP_HEIGHT_PCT, progress + 30).apply();
                    }

                    @Override
                    public void onStartTrackingTouch(SeekBar bar) {}

                    @Override
                    public void onStopTrackingTouch(SeekBar bar) {}
                });
        root.addView(heightLabel);
        root.addView(height);

        Runnable updateHeightEnabled =
                () -> {
                    int mode = prefs.getInt(PREF_POPUP_MODE, 0);
                    boolean enabled = mode == 3 || mode == 4;
                    height.setEnabled(enabled);
                    heightLabel.setAlpha(enabled ? 1f : 0.5f);
                };
        updateHeightEnabled.run();
        modes.setOnCheckedChangeListener(
                (group, checkedId) -> {
                    View checked = group.findViewById(checkedId);
                    if (checked == null || !(checked.getTag() instanceof Integer)) return;
                    prefs.edit().putInt(PREF_POPUP_MODE, (Integer) checked.getTag()).apply();
                    updateHeightEnabled.run();
                });

        TextView popupHint = new TextView(activity);
        popupHint.setText(
                "Dica: \"Painel na parte de baixo\" ou \"Janela no centro\" ajudam extensões"
                        + " com controles deslizantes, como equalizadores. Vale para o próximo"
                        + " pop-up aberto.");
        popupHint.setAlpha(0.7f);
        popupHint.setPadding(0, dp(activity, 4), 0, dp(activity, 12));
        root.addView(popupHint);

        root.addView(header(activity, "Apps instalados (PWA)"));
        CheckBox bar = new CheckBox(activity);
        bar.setText("Mostrar barra do app com o botão de extensões");
        bar.setChecked(prefs.getBoolean(PREF_PWA_BAR, true));
        bar.setOnCheckedChangeListener(
                (button, checked) -> prefs.edit().putBoolean(PREF_PWA_BAR, checked).apply());
        root.addView(bar);
        TextView barHint = new TextView(activity);
        barHint.setText(
                "Desmarque para abrir os apps em tela cheia, sem barra. Vale na próxima vez que"
                        + " o app for aberto. Para instalar um site: menu ⋮ > Instalar app.");
        barHint.setAlpha(0.7f);
        barHint.setPadding(0, dp(activity, 4), 0, dp(activity, 12));
        root.addView(barHint);

        ScrollView scroll = new ScrollView(activity);
        scroll.addView(root);

        new AlertDialog.Builder(activity)
                .setTitle("Titanium+")
                .setView(scroll)
                .setPositiveButton(android.R.string.ok, null)
                .show();
    }

    private static TextView header(Activity activity, String text) {
        TextView view = new TextView(activity);
        view.setText(text);
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        view.setTypeface(view.getTypeface(), android.graphics.Typeface.BOLD);
        view.setPadding(0, dp(activity, 12), 0, dp(activity, 4));
        return view;
    }

    private static String heightText(int pct) {
        return "Altura do painel / janela: " + pct + "%";
    }

    private static int dp(Activity activity, int value) {
        return Math.round(
                TypedValue.applyDimension(
                        TypedValue.COMPLEX_UNIT_DIP,
                        value,
                        activity.getResources().getDisplayMetrics()));
    }
}
