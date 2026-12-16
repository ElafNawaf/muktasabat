#!/usr/bin/env bash
# DNS / cPanel reachability check (public DNS data and HTTP status codes only).
for h in muktasabat.com www.muktasabat.com mail.muktasabat.com cpanel.muktasabat.com webmail.muktasabat.com mro.com.sa www.mro.com.sa mail.mro.com.sa cpanel.mro.com.sa mrc.sa; do
  echo "$h A=$(dig +short A $h @8.8.8.8 | tr '\n' ' ') CNAME=$(dig +short CNAME $h @8.8.8.8)"
done
for d in muktasabat.com mro.com.sa; do echo "$d NS=$(dig +short NS $d @8.8.8.8|tr '\n' ' ') MX=$(dig +short MX $d @8.8.8.8|tr '\n' ' ')"; done
echo "PTR 192.185.102.198 = $(dig +short -x 192.185.102.198 @8.8.8.8)"
H=$(dig +short -x 192.185.102.198 @8.8.8.8 | sed 's/\.$//')
for u in "https://$H:2083/" "https://192.185.102.198:2083/" "https://mail.mro.com.sa:2083/" "https://mail.muktasabat.com:2083/" "https://www.mro.com.sa:2083/" "https://muktasabat.com/cpanel"; do
  echo "$u -> $(curl -s -o /dev/null -m 15 -w '%{http_code} %{ssl_verify_result}' "$u")"
done
[ -n "$H" ] && echo | timeout 10 openssl s_client -connect $H:2083 -servername $H 2>/dev/null | openssl x509 -noout -subject -ext subjectAltName 2>/dev/null | head -3
echo | timeout 10 openssl s_client -connect 192.185.102.198:2083 -servername mail.mro.com.sa 2>/dev/null | openssl x509 -noout -subject -ext subjectAltName 2>/dev/null | head -3
