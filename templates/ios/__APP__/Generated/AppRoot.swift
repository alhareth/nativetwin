import SwiftUI
import Core

struct AppRoot: View {
    var body: some View {
        NavigationStack {
            Text(verbatim: "{{APP_NAME_SWIFT}}")
                .font(.title)
                .navigationTitle(Text(verbatim: "{{APP_NAME_SWIFT}}"))
        }
        .preferredColorScheme(Appearance.colorScheme)
    }
}
