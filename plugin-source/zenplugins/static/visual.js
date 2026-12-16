/* Trusted host. This component is deliberately separate from crmApp/ZenModules. */
(function () {
    'use strict';
    const t = key => window.ZenI18n.t(key);
    const icon = path => '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + path + '</svg>';
    const icons = {
        'Raporty': icon('<path d="M4 19h16M7 15V9m5 6V5m5 10v-4"/>'),
        'Sprzedaż': icon('<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-3.9M15 3a4 4 0 0 1 0 8"/><circle cx="9" cy="7" r="4"/>'),
        'Organizacja pracy': icon('<rect x="4" y="5" width="16" height="16" rx="3"/><path d="M9 3h6v4H9zM8 13l2 2 5-5"/>'),
        'Integracje': icon('<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><path d="M17.5 14v7M14 17.5h7"/>')
    };
    // Only host-owned SVG is allowed in the store and navigation.
    const namedPaths = {"apps": "<rect x=\"3\" y=\"3\" width=\"7\" height=\"7\" rx=\"2\"/><rect x=\"14\" y=\"3\" width=\"7\" height=\"7\" rx=\"2\"/><rect x=\"3\" y=\"14\" width=\"7\" height=\"7\" rx=\"2\"/><rect x=\"14\" y=\"14\" width=\"7\" height=\"7\" rx=\"2\"/>", "chart": "<path d=\"M4 19h16M7 15V9m5 6V5m5 10v-4\"/>", "users": "<circle cx=\"9\" cy=\"7\" r=\"4\"/><path d=\"M2 21v-2a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v2M16 3a4 4 0 0 1 0 8M22 21v-2a4 4 0 0 0-3-4\"/>", "checklist": "<rect x=\"4\" y=\"4\" width=\"16\" height=\"17\" rx=\"2\"/><path d=\"M9 3h6v4H9zM8 14l2 2 6-6\"/>", "drive": "<path d=\"m9 3 6 0 7 12-3 6H5l-3-6L9 3zm0 0 7 12H2m13-12L8 15l-3 6m3-6h14\"/>", "message": "<path d=\"M21 11a8 8 0 0 1-8 8H7l-4 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4zM7 8h10M7 12h7\"/>", "workflow": "<rect x=\"2\" y=\"9\" width=\"6\" height=\"6\" rx=\"2\"/><rect x=\"16\" y=\"2\" width=\"6\" height=\"6\" rx=\"2\"/><rect x=\"16\" y=\"16\" width=\"6\" height=\"6\" rx=\"2\"/><path d=\"M8 12h4V5h4m-4 7v7h4\"/>", "receipt": "<path d=\"M5 3h14v18l-3-2-4 2-4-2-3 2V3zm4 5h6m-6 4h6m-6 4h3\"/>", "mail": "<rect x=\"3\" y=\"5\" width=\"18\" height=\"14\" rx=\"2\"/><path d=\"m3 6 9 7 9-7\"/>", "cart": "<path d=\"M2 3h3l3 13h11l3-9H6\"/><circle cx=\"9\" cy=\"21\" r=\"1\"/><circle cx=\"18\" cy=\"21\" r=\"1\"/>", "warehouse": "<path d=\"M3 21V8l9-5 9 5v13M7 21V11h10v10M7 15h10M7 18h10\"/>", "spreadsheet": "<rect x=\"4\" y=\"3\" width=\"16\" height=\"18\" rx=\"2\"/><path d=\"M4 8h16M4 13h16M4 17h16M10 8v13M15 8v13\"/>", "folder": "<path d=\"M3 7V4h7l2 3h9v13H3V7z\"/>", "document": "<path d=\"M5 3h9l5 5v13H5V3zm9 0v5h5M8 12h8M8 16h6\"/>", "calendar": "<rect x=\"3\" y=\"5\" width=\"18\" height=\"16\" rx=\"2\"/><path d=\"M7 2v6m10-6v6M3 10h18M7 14h2m6 0h2\"/>", "settings": "<circle cx=\"12\" cy=\"12\" r=\"4\"/><path d=\"M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M19 5l-2 2M7 17l-2 2\"/>"};
    window.ZenPluginVisual = {names:Object.keys(namedPaths), named:name=>icon(Object.hasOwn(namedPaths,name)?namedPaths[name]:namedPaths.apps), icon: category => icons[category] || icons['Integracje']};

})();
