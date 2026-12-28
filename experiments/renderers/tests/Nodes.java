// The eyes of device_android.py: what Android gives to a screen reader, as one line of JSON for each
// line it reads. `uiautomator dump` does the same, but leaves out a field's hint and takes seconds.
// It runs in the emulator's shell, next to the code of uiautomator, and never in an app.
import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.UiAutomation;
import android.graphics.Rect;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import org.json.JSONArray;
import org.json.JSONObject;

public final class Nodes {
    public static void main(String[] arguments) throws Exception {
        Class<?> shell = Class.forName("com.android.uiautomator.core.UiAutomationShellWrapper");
        Object wrapper = shell.getConstructor().newInstance();
        shell.getMethod("connect").invoke(wrapper);
        UiAutomation automation = (UiAutomation) shell.getMethod("getUiAutomation").invoke(wrapper);
        AccessibilityServiceInfo info = automation.getServiceInfo();
        info.flags |= AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
        automation.setServiceInfo(info);
        BufferedReader requests = new BufferedReader(new InputStreamReader(System.in));
        System.out.println("ready");
        while (requests.readLine() != null) {
            automation.clearCache();
            JSONArray windows = new JSONArray();
            for (AccessibilityWindowInfo window : automation.getWindows()) {
                AccessibilityNodeInfo root = window.getRoot();
                if (root != null) windows.put(read(root));
            }
            System.out.println(windows);
        }
        System.exit(0);
    }

    private static JSONObject read(AccessibilityNodeInfo node) throws Exception {
        Rect bounds = new Rect();
        node.getBoundsInScreen(bounds);
        AccessibilityNodeInfo label = node.getLabeledBy();
        JSONObject found = new JSONObject()
            .put("package", text(node.getPackageName())).put("class", text(node.getClassName()))
            .put("text", node.isShowingHintText() ? "" : text(node.getText())).put("hint", text(node.getHintText()))
            .put("description", text(node.getContentDescription()))
            .put("label", label == null ? "" : text(label.getText()))
            .put("checked", node.isChecked()).put("focused", node.isFocused()).put("focusable", node.isFocusable())
            .put("enabled", node.isEnabled()).put("heading", node.isHeading()).put("live", node.getLiveRegion())
            .put("bounds", new JSONArray().put(bounds.left).put(bounds.top).put(bounds.right).put(bounds.bottom));
        JSONArray children = new JSONArray();
        for (int index = 0; index < node.getChildCount(); index++) {
            AccessibilityNodeInfo child = node.getChild(index);
            if (child != null && child.isVisibleToUser()) children.put(read(child));
        }
        return found.put("children", children);
    }

    private static String text(CharSequence found) {
        return found == null ? "" : found.toString();
    }
}
