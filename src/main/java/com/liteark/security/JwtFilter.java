package com.liteark.security;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.liteark.common.R;
import com.liteark.entity.User;
import com.liteark.mapper.UserMapper;
import com.liteark.util.JwtUtil;
import lombok.RequiredArgsConstructor;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;
import org.springframework.web.filter.OncePerRequestFilter;

import javax.servlet.FilterChain;
import javax.servlet.ServletException;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.util.Collections;

@Component
@RequiredArgsConstructor
public class JwtFilter extends OncePerRequestFilter {
    private final JwtUtil jwtUtil;
    private final UserMapper userMapper;
    private final ObjectMapper objectMapper;

    /** 允许通过短期票据（query token）访问的资源：<a>/<img>/iframe 无法携带 Authorization 头。 */
    private static final String TICKET_PATH = "/api/files/";
    private static final String[] TICKET_SUFFIXES = {"/download", "/preview", "/thumbnail", "/office-preview"};

    @Override
    protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res, FilterChain chain)
            throws ServletException, IOException {
        String h = req.getHeader("Authorization");
        String token = null;
        if (StringUtils.hasText(h) && h.startsWith("Bearer ")) {
            token = h.substring(7);
        } else {
            // 仅白名单路径接受 query token，且必须是服务端签发的短期下载票据（不接受裸 JWT）
            String q = req.getParameter("token");
            if (StringUtils.hasText(q) && ticketPath(req.getRequestURI())) {
                Long uid = jwtUtil.downloadUserId(q);
                if (uid != null) authenticate(uid, res, req);
                chain.doFilter(req, res);
                return;
            }
        }
        // 二次验证中间态令牌只用于验证码接口，不能当作已登录凭证
        if (token != null && !jwtUtil.isPending(token)) {
            try {
                Long uid = jwtUtil.userId(token);
                int tv = jwtUtil.tokenVersion(token);
                User u = userMapper.selectById(uid);
                if (u == null || tv != (u.getTokenVersion() == null ? 0 : u.getTokenVersion())) {
                    write(res, 401, "登录已失效，请重新登录");
                    return;
                }
                if (u.getMustChangePassword() != null && u.getMustChangePassword() == 1
                        && !passwordChangePath(req.getRequestURI())) {
                    write(res, 403, "请先修改初始密码");
                    return;
                }
                authenticate(uid, res, req);
            } catch (Exception e) {
                SecurityContextHolder.clearContext();
            }
        }
        chain.doFilter(req, res);
    }

    private void authenticate(Long uid, HttpServletResponse res, HttpServletRequest req) {
        UsernamePasswordAuthenticationToken auth =
                new UsernamePasswordAuthenticationToken(uid, null, Collections.emptyList());
        SecurityContextHolder.getContext().setAuthentication(auth);
    }

    private static boolean ticketPath(String uri) {
        if (uri == null) return false;
        if (uri.endsWith("/api/admin/logs/export")) return true;
        if (!uri.contains(TICKET_PATH)) return false;
        String tail = uri.substring(uri.indexOf(TICKET_PATH) + TICKET_PATH.length());
        for (String suffix : TICKET_SUFFIXES) if (tail.endsWith(suffix)) return true;
        return false;
    }

    private static boolean passwordChangePath(String uri) {
        if (uri == null) return false;
        return uri.endsWith("/api/auth/password") || uri.endsWith("/api/auth/logout") || uri.endsWith("/api/auth/me");
    }

    private void write(HttpServletResponse res, int status, String msg) throws IOException {
        SecurityContextHolder.clearContext();
        res.setStatus(status);
        res.setContentType("application/json;charset=utf-8");
        res.getWriter().write(objectMapper.writeValueAsString(R.fail(status, msg)));
    }
}
