package ir.bakhshnameh.app;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

public class MainActivity extends Activity {
    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (!Python.isStarted()) Python.start(new AndroidPlatform(this));
        String url = Python.getInstance().getModule("bakhshnameh")
                .callAttr("start", getFilesDir().getAbsolutePath()).toString();
        WebView web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if ("127.0.0.1".equals(r.getUrl().getHost())) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, r.getUrl()));
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "برنامه‌ای برای باز کردن لینک نیست", Toast.LENGTH_LONG).show();
                }
                return true;
            }
        });
        setContentView(web);
        web.loadUrl(url);
    }
}
