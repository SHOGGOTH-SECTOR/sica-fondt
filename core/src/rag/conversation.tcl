package require Tcl 8.6
package require sqlite3
namespace eval conversation {}

proc conversation::init {db} {
    $db timeout 5000
    $db eval {
        CREATE TABLE IF NOT EXISTS conversation_exchange (
            scope TEXT NOT NULL, id TEXT NOT NULL, revision INTEGER NOT NULL,
            speaker TEXT NOT NULL, provenance TEXT NOT NULL, body TEXT NOT NULL,
            changes TEXT NOT NULL, PRIMARY KEY(scope, id), UNIQUE(scope, revision)
        );
        CREATE TABLE IF NOT EXISTS conversation_item (
            scope TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
            basis TEXT NOT NULL, attribution TEXT NOT NULL, source TEXT NOT NULL,
            reading TEXT NOT NULL, recorded_in TEXT NOT NULL, PRIMARY KEY(scope, kind, name)
        );
    }
}

proc conversation::room {scope} {
    if {[llength $scope] != 2 || [lindex $scope 0] eq "" || [lindex $scope 1] eq ""} {
        error "expected server and room IDs"
    }
    return [list {*}$scope]
}

proc conversation::revision {db scope} {
    $db onecolumn {SELECT coalesce(max(revision),0) FROM conversation_exchange WHERE scope=$scope}
}

proc conversation::record {db roomScope expected exchange changes} {
    set scope [room $roomScope]
    foreach field {id speaker provenance text} {
        set $field [dict get $exchange $field]
    }
    if {$id eq "" || $speaker eq "" || $provenance eq ""} {error "missing exchange identity"}
    # Tcl 8.6 uses modified UTF-8 internally. Bind standard UTF-8 bytes
    # explicitly so other SQLite clients can read supplementary characters.
    set utf8 [encoding convertto utf-8 $text]
    set normalized {}
    foreach change $changes {lappend normalized [list {*}$change]}
    $db transaction immediate {
        set replay [$db onecolumn {SELECT revision FROM conversation_exchange
            WHERE scope=$scope AND id=$id AND speaker=$speaker AND provenance=$provenance
            AND (body=CAST(@utf8 AS TEXT) OR body=$text) AND changes=$normalized}]
        if {$replay ne ""} {
            set rev $replay
        } else {
            if {[$db exists {SELECT 1 FROM conversation_exchange WHERE scope=$scope AND id=$id}]} {
                error "conflicting delivery ID"
            }
            set rev [revision $db $scope]
            if {$rev ne $expected} {error "stale conversation revision"}
            incr rev
            $db eval {INSERT INTO conversation_exchange(scope,id,revision,speaker,provenance,body,changes)
                VALUES ($scope,$id,$rev,$speaker,$provenance,CAST(@utf8 AS TEXT),$normalized)}
            foreach change $normalized {applyChange $db $scope $id $change}
        }
    }
    return $rev
}

proc conversation::applyChange {db scope id change} {
    lassign $change op kind name basis attribution source reading
    if {$name eq "" || $kind ni {participant situation understanding unfinished relationship interpretation}} {
        error "unknown context kind or empty name"
    }
    if {$op eq "clear" && [llength $change] == 3} {
        $db eval {DELETE FROM conversation_item WHERE scope=$scope AND kind=$kind AND name=$name}
        return
    }
    if {$op ne "set" || [llength $change] != 7 || $basis ni {reported inferred} || $attribution eq ""} {
        error "invalid context change"
    }
    if {![$db exists {SELECT 1 FROM conversation_exchange WHERE scope=$scope AND id=$source}]} {
        error "missing source in conversation"
    }
    $db eval {INSERT OR REPLACE INTO conversation_item(scope,kind,name,basis,attribution,source,reading,recorded_in)
        VALUES ($scope,$kind,$name,$basis,$attribution,$source,$reading,$id)}
}

proc conversation::recall {db roomScope id} {
    set scope [room $roomScope]
    set result {}
    $db eval {SELECT id,revision,speaker,provenance,CAST(body AS BLOB) AS bytes FROM conversation_exchange
              WHERE scope=$scope AND id=$id} {
        set result [dict create id $id revision $revision speaker $speaker provenance $provenance text [encoding convertfrom utf-8 $bytes]]
    }
    return $result
}

proc conversation::resume {db roomScope {recentCount 8} {itemLimit -1}} {
    set scope [room $roomScope]
    if {![string is integer -strict $recentCount] || $recentCount < 0} {error "invalid recent count"}
    if {![string is integer -strict $itemLimit] || $itemLimit < -1} {error "invalid item limit"}
    $db transaction {
        set rev [revision $db $scope]
        set recent {}
        $db eval {SELECT id FROM (SELECT id,revision FROM conversation_exchange
                  WHERE scope=$scope ORDER BY revision DESC LIMIT $recentCount) ORDER BY revision} {
            lappend recent [recall $db $scope $id]
        }
        set items {}
        $db eval {SELECT kind,name,basis,attribution,source,reading,recorded_in FROM conversation_item
                  WHERE scope=$scope ORDER BY CASE WHEN $itemLimit >= 0 AND kind='unfinished' THEN 0 ELSE 1 END,
                  kind,name LIMIT $itemLimit} {
            lappend items [dict create kind $kind name $name basis $basis attribution $attribution \
                recorded_in $recorded_in evidence [recall $db $scope $source] reading $reading]
        }
    }
    return [dict create revision $rev recent $recent items $items]
}
