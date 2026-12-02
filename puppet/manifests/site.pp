# Entry point for local Puppet configuration management.
# Run unprivileged with user-level --confdir and --vardir.
node default {
  include nginx_vhost
}

