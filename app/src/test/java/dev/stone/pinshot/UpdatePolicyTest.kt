package dev.stone.pinshot

import org.junit.Assert.*
import org.junit.Test

class UpdatePolicyTest {
    @Test fun buildNumbersDetermineUpdates() {
        assertTrue(UpdatePolicy.notify(6, 5, -1, false)) // versionName may remain 1.5.1
        assertFalse(UpdatePolicy.notify(5, 5, -1, true))
        assertFalse(UpdatePolicy.notify(4, 5, -1, true))
    }
    @Test fun skipIsPerBuildAndManualOverridesIt() {
        assertFalse(UpdatePolicy.notify(6, 5, 6, false))
        assertTrue(UpdatePolicy.notify(6, 5, 6, true))
        assertTrue(UpdatePolicy.notify(7, 5, 6, false))
    }
    @Test fun automaticIntervalIncludesFailures() {
        assertTrue(UpdatePolicy.due(100, 0))
        assertFalse(UpdatePolicy.due(101, 100))
        assertFalse(UpdatePolicy.shouldRequest(101, 100, false))
        assertTrue(UpdatePolicy.shouldRequest(101, 100, true))
        assertFalse(UpdatePolicy.due(100 + UpdatePolicy.INTERVAL - 1, 100))
        assertTrue(UpdatePolicy.due(100 + UpdatePolicy.INTERVAL, 100))
        assertTrue(UpdatePolicy.due(99, 100)) // clock was corrected backwards
    }
}
