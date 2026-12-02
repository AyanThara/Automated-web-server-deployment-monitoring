# Manages a separate Nginx virtual host on 127.0.0.1:8081 without modifying
# Ansible-managed /opt/homebrew/etc/nginx/nginx.conf or port 8080.
class nginx_vhost (
  String               $bind_address    = '127.0.0.1',
  Integer[1024, 65535] $port            = 8081,
  String               $server_name     = 'localhost 127.0.0.1',
  String               $docroot         = '/opt/homebrew/var/www/puppet-demo',
  String               $vhost_path      = '/opt/homebrew/etc/nginx/servers/puppet_8081.conf',
  String               $nginx_bin       = '/opt/homebrew/bin/nginx',
  String               $nginx_pid_file  = '/opt/homebrew/var/run/nginx.pid',
  Optional[String]     $validate_script = undef,
) {
  $effective_validate_script = $validate_script ? {
    undef   => "${settings::vardir}/validate_nginx_vhost.sh",
    default => $validate_script,
  }

  if $validate_script == undef {
    file { $effective_validate_script:
      ensure => file,
      mode   => '0755',
      source => 'puppet:///modules/nginx_vhost/validate_nginx_vhost.sh',
    }
  }

  $vhost_requires = $validate_script == undef ? {
    true  => [File[$docroot], File[$effective_validate_script]],
    false => File[$docroot],
  }

  file { $docroot:
    ensure => directory,
    mode   => '0755',
  }

  file { "${docroot}/index.html":
    ensure  => file,
    mode    => '0644',
    source  => 'puppet:///modules/nginx_vhost/index.html',
    require => File[$docroot],
  }

  file { $vhost_path:
    ensure       => file,
    mode         => '0644',
    backup       => false,
    content      => epp('nginx_vhost/puppet_8081.conf.epp', {
      bind_address => $bind_address,
      port         => $port,
      server_name  => $server_name,
      docroot      => $docroot,
    }),
    validate_cmd => "/bin/sh ${effective_validate_script} %",
    require      => $vhost_requires,
    notify       => Exec['nginx_reload_puppet_vhost'],
  }

  exec { 'nginx_reload_puppet_vhost':
    command     => "${nginx_bin} -t && ${nginx_bin} -s reload",
    provider    => 'shell',
    refreshonly => true,
    onlyif      => "/bin/test -s ${nginx_pid_file} && /bin/kill -0 \$(/bin/cat ${nginx_pid_file})",
  }
}

