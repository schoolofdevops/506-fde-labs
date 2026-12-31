# Sourced by the module 25 check scripts. Module 25 starts no service: no practice ERP, no database, no page, no model endpoint, no network.
# It only sets the two folders the scripts need and says which of the lab's ports are in use, so the check can prove it left none behind.
here="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
lab="$here/../fde-lab"

port_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

busy_ports() {
  local p
  for p in 5460 8600 8610 8611 8612 8613; do
    if port_open "$p"; then echo "busy $p"; fi
  done
  return 0
}
